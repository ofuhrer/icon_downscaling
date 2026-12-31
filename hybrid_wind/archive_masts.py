"""Audit actual input measurements and continuity of the fixed reporting network."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.spatial.distance import pdist

from .archive_holdouts import CORRECTED, MASTS, assign, screened
from .conditional import HOUR
from .corridor_station_effect import NETWORK_MASK
from .network_transfer import standard
from .point_year import CALENDAR
from .produce import digest
from .reconcile import calendar
from .season_budget import read


def nearby(m, ids, e, n):
    lookup = pd.Index(ids)
    i = lookup.get_indexer(m.nat_abbr)
    if e.shape != n.shape or e.shape != ids.shape or not np.isfinite(e + n).all():
        raise ValueError("invalid reference stations")
    close = np.hypot(m.e_coord - e[i], m.n_coord - n[i]) < 50
    return m.loc[(i >= 0) & close & m.smn & m.height_ag.between(6, 15)].reset_index(drop=True)


def site_record(episodes, table):
    """Contrast only installation windows with retained reports."""
    k = np.unique(episodes)
    if not len(k) or k.min() < 0 or k.max() >= len(table):
        raise ValueError("missing installation")
    m = table.iloc[k]
    if m.nat_abbr.nunique() != 1 or not np.isfinite(m[["height_ag", "height_on_roof"]]).all().all():
        raise ValueError("mixed records or missing heights")
    return dict(
        episodes=len(k),
        ids=m.installation_id.nunique(),
        move=pdist(m[["e_coord", "n_coord"]]).max(initial=0),
        height=np.ptp(m.height_ag.to_numpy()),
        roof=np.ptp(m.height_on_roof.to_numpy()),
        standard=(m.height_ag.eq(10) & m.height_on_roof.eq(0)).all(),
    )


def audit(h, mode):
    if mode not in ("pilot", "archive"):
        raise ValueError("expected pilot or archive")
    raw = h / "smn_corrected-vals_fkl010h0_2005-2025.csv"
    meta = h / "installations.csv"
    folder = h / "calendar-0494f83/months"
    schedule = folder / "days.jsonl"
    if (digest(raw), digest(meta), digest(schedule)) != (CORRECTED, MASTS, CALENDAR):
        raise ValueError("wrong source")
    files = {r["stations"]: r["stations_sha"] for r in calendar(schedule)}
    if len(files) != 240:
        raise ValueError("incomplete calendar")
    a = read(h / "network20-ba07284/archive-mask.npz", NETWORK_MASK)
    ids, ends, active = a["context"], a["ending"], a["active"]
    np.testing.assert_array_equal(
        ends, np.arange("2005-01-01T01", "2025-01-01T01", dtype="datetime64[h]")
    )
    years = (ends - HOUR).astype("datetime64[Y]").astype(int) + 1970
    fixed = standard(active, years)
    table = pd.read_csv(meta)
    data = pd.read_csv(raw, usecols=["datetime", "param_short", *ids])
    data.index = pd.to_datetime(data.pop("datetime").astype(str), format="%Y%m%d%H%M")
    if not data.index.is_unique or not data.pop("param_short").eq("fkl010h0").all():
        raise ValueError("ambiguous series")
    first = read(folder / "2005-01.npz", files["2005-01.npz"])
    records = nearby(table, ids, first["x"], first["north"])
    use = np.isin(years, [2005, 2020]) if mode == "pilot" else np.ones_like(years, bool)
    t = ends[use]
    episodes = assign(t, ids, records)
    speed, q = screened(data.loc[pd.to_datetime(t), ids].to_numpy(dtype="f4"), episodes)
    good = q == 0
    np.testing.assert_array_equal(good, active[use])
    seen = []
    for file, sha in files.items():
        if mode == "pilot" and int(file[:4]) not in (2005, 2020):
            continue
        part = read(folder / file, sha)
        if part["mask_sha"] != NETWORK_MASK or set(part["excluded"]) & set(ids):
            raise ValueError("incorrect conditioning network")
        for k in ("ids", "x", "north", "excluded"):
            np.testing.assert_array_equal(first[k], part[k])
        ix = np.searchsorted(t, part["ending_utc"])
        np.testing.assert_array_equal(t[ix], part["ending_utc"])
        np.testing.assert_array_equal(part["ids"], ids)
        np.testing.assert_array_equal(part["y"], np.where(good[ix], speed[ix], np.nan))
        seen.append(ix)
    np.testing.assert_array_equal(np.concatenate(seen), np.arange(len(t)))
    rows = []
    for yr in np.unique(years[use]):
        ix = years[use] == yr
        for name, sel in [("all", np.ones_like(fixed)), ("fixed", fixed)]:
            status = q[ix][:, sel]
            k = episodes[ix][:, sel][status == 0]
            ground = records.height_ag.to_numpy()[k] == 10
            ground &= records.height_on_roof.to_numpy()[k] == 0
            rows.append(
                dict(
                    year=yr,
                    group=name,
                    retained=len(k),
                    ground=ground.sum(),
                    minimum=(status == 0).sum(1).min(),
                    undated=(status == 1).sum(),
                    missing=(status == 2).sum(),
                    zeros=(status == 3).sum(),
                    outside=(status == 4).sum(),
                )
            )
    annual = pd.DataFrame(rows)
    if mode == "archive":
        pilot = pd.read_csv("../pilot/annual.csv")
        pd.testing.assert_frame_equal(
            annual[annual.year.isin([2005, 2020])].reset_index(drop=True), pilot
        )
    annual.to_csv("annual.csv", index=False)
    sites = pd.DataFrame(
        [
            dict(
                site=key,
                fixed=fixed[i],
                core=a["core"][i],
                reports=good[:, i].sum(),
                **site_record(episodes[good[:, i], i], records),
            )
            for i, key in enumerate(ids)
            if good[:, i].any()
        ]
    )
    sites.to_csv("sites.csv", index=False)
    print("checked hours", len(t))
    print(
        annual.groupby("group")[["retained", "ground", "undated", "missing", "zeros", "outside"]]
        .sum()
        .to_string()
    )
    for group, d in (("all", sites), ("fixed", sites[sites.fixed]), ("core", sites[sites.core])):
        print(
            group,
            len(d),
            "multiple windows, distinct IDs, moved >=10 m, changed height or roof, always standard",
            (d.episodes > 1).sum(),
            (d.ids > 1).sum(),
            (d.move >= 10).sum(),
            ((d.height > 0) | (d.roof > 0)).sum(),
            d.standard.sum(),
        )


if __name__ == "__main__":
    audit(Path(sys.argv[1]), sys.argv[2])
