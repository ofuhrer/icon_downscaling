"""Build the historical SwissMetNet verification panel, separate from conditioning."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional import HOUR
from .corridor_events import PREDICTIONS
from .corridor_station_effect import NETWORK_MASK
from .daily_product import indices
from .neighbourhood_score import TERRAIN
from .network_spread import PLAN
from .opening_joint import COORDS
from .point_year import CALENDAR, PLANS
from .produce import digest
from .reconcile import calendar
from .replay import save
from .season_budget import read
from .valley_exposure import ARCHIVE
from .verification_plan import annual_sets

CORRECTED = "1befa18e5b9f01aafecdd005d2ede4c4cc8bd7b42cfa8cd60725bd076e1d5781"
MASTS = "35f4e5d2f4670f9ab91c96039e1539859080f32e8ba6d38b0ea01860f5f134dd"
OPENING = "f486bd406f754b397d4dfab0fcd7870a19a40c8817a5aa0ce4f03d9f21db6696"


def assign(ends, ids, records):
    """Resolve each observation using its UTC ending date. -1 means no eligible mast."""
    if (
        len(np.unique(ids)) != len(ids)
        or ends.ndim != 1
        or np.any(np.diff(ends) <= np.timedelta64(0, "h"))
    ):
        raise ValueError("duplicated sites or unordered time")
    days = ends.astype("datetime64[D]")
    site = pd.Index(ids)
    out = np.full((len(ends), len(ids)), -1, dtype="i4")
    for k, r in enumerate(records.itertuples()):
        if not r.smn or not 6 <= r.height_ag <= 15 or r.nat_abbr not in site:
            continue
        j = site.get_loc(r.nat_abbr)
        start = np.datetime64(r.since_date, "D")
        stop = (
            np.datetime64(r.till_date, "D")
            if pd.notna(r.till_date)
            else np.datetime64("2100-01-01")
        )
        if np.isnat(start) or start >= stop:
            raise ValueError("bad installation dates")
        a, b = np.searchsorted(days, start, side="right"), np.searchsorted(days, stop)
        if np.any(out[a:b, j] >= 0):
            raise ValueError("overlapping installations")
        out[a:b, j] = k
    return out


def screened(y, index):
    """Preserve measured calms for sensitivity, distinguish unreported and undated hours."""
    if y.shape != index.shape or np.isinf(y).any():
        raise ValueError("invalid observation matrix")
    quality = np.zeros(y.shape, dtype="u1")
    quality[(y < 0) | (y > 75)] = 4
    quality[y == 0] = 3
    quality[np.isnan(y)] = 2
    quality[index < 0] = 1
    return np.where((quality == 0) | (quality == 3), y, np.nan), quality


def verify_packages(h, ends, ids, excluded, pilot):
    folder = h / "calendar-0494f83/months"
    if digest(folder / "days.jsonl") != CALENDAR:
        raise ValueError("changed calendar")
    days = calendar(folder / "days.jsonl")
    packages = {r["stations"]: r["stations_sha"] for r in days}
    if len(packages) != 240:
        raise ValueError("missing months")
    seen = []
    for file, sha in packages.items():
        if pilot and not (file == "2005-01.npz" or file.startswith("2020-")):
            continue
        m = read(folder / file, sha)
        if m["mask_sha"] != NETWORK_MASK or set(m["ids"]) & set(excluded):
            raise ValueError("holdout in conditioning network")
        np.testing.assert_array_equal(m["excluded"], excluded)
        np.testing.assert_array_equal(m["ids"], ids)
        seen.append(m["ending_utc"])
    np.testing.assert_array_equal(np.concatenate(seen), ends)


def check_opening(h, d):
    o = read(h / "opening-9d1a037/observed.npz", OPENING)
    c = read(h / "opening-9d1a037/coords.npz", COORDS)
    ix = pd.Index(d["ids"]).get_indexer(o["ids"])
    if np.any(ix < 0) or len(ix) != 4:
        raise ValueError("missing opening sites")
    np.testing.assert_array_equal(c["ids"], o["ids"])
    np.testing.assert_array_equal(o["ending_utc"], d["ending_utc"][:48])
    np.testing.assert_array_equal(np.isfinite(d["speed"][:48]).any(0), np.isin(d["ids"], o["ids"]))
    np.testing.assert_allclose(d["speed"][:48, ix], o["hourly"], atol=2e-6, rtol=0)
    k = d["episode"][:48, ix]
    for key in ("e", "n"):
        np.testing.assert_array_equal(d[key][k], np.broadcast_to(c[key][0], k.shape))
    print("opening matched", o["ids"], flush=True)


def compare(h, d, year):
    kind = "development" if year == 2020 else "transfer"
    ref = read(h / f"corridor-{kind}-8893511/predictions-{year}.npz", PREDICTIONS[year])
    plan = read(
        h
        / ("quality-747e56d" if year == 2020 else "quality-reserved-747e56d")
        / f"plan-{year}.npz",
        PLANS.get(year, PLAN),
    )
    np.testing.assert_array_equal(plan["ids"], ref["ids"])
    np.testing.assert_array_equal(plan["ids"][plan["smn"]], d["ids"])
    r = np.searchsorted(d["ending_utc"], ref["ending"])
    np.testing.assert_array_equal(d["ending_utc"][r], ref["ending"])
    x = d["speed"][r]
    y = ref["obs"][:, plan["smn"]]
    both = np.isfinite(x) & np.isfinite(y)
    delta = np.abs(x[both] - y[both])
    print(
        year,
        "common, archive only, archive only zeros, reference only, max difference, over 0.051",
        both.sum(),
        np.isfinite(x).sum() - both.sum(),
        ((x == 0) & ~both).sum(),
        np.isfinite(y).sum() - both.sum(),
        delta.max(),
        (delta > 0.051).sum(),
        flush=True,
    )
    np.testing.assert_array_equal(
        d["ground"][d["episode"][r][both]],
        np.broadcast_to(plan["ground"][plan["smn"]], x.shape)[both],
    )
    if not both.any(0).all() or (delta > 0.051).any():
        raise ValueError("unmatched corrected or archived speeds")


def build(h, pilot):
    raw = h / "smn_corrected-vals_fkl010h0_2005-2025.csv"
    installs = h / "installations.csv"
    target = h.parent / "sek2020/annual-target.npz"
    grid = h / "withhold-97fcc84/grid.npz"
    for path, sha in [
        (raw, CORRECTED),
        (installs, MASTS),
        (target, ARCHIVE["annual-target"]),
        (grid, TERRAIN),
    ]:
        if digest(path) != sha:
            raise ValueError(f"changed {path.name}")
    mask = read(h / "network20-ba07284/archive-mask.npz", NETWORK_MASK)
    with np.load(target) as a:
        excluded = a["ids"]
        ids = excluded[a["smn"].astype(bool)]
    if len(ids) != 19 or len(excluded) != 83 or set(mask["context"]) & set(excluded):
        raise ValueError("incorrect split")
    ends = np.arange("2005-01-01T01", "2025-01-01T01", dtype="datetime64[h]")
    np.testing.assert_array_equal(ends, mask["ending"])
    if pilot:
        month = (ends - HOUR).astype("datetime64[M]")
        ends = ends[
            (month == np.datetime64("2005-01"))
            | (month.astype("datetime64[Y]") == np.datetime64("2020"))
        ]
    verify_packages(h, ends, mask["context"], excluded, pilot)
    m = pd.read_csv(installs)
    m = m[
        m.smn
        & m.nat_abbr.isin(ids)
        & (m.till_date.fillna("2100") > "2005-01-01")
        & (m.since_date < "2025-01-01")
        & m.height_ag.between(6, 15)
    ].reset_index(drop=True)
    if not np.isfinite(m[["e_coord", "n_coord", "height_on_roof"]]).all().all():
        raise ValueError("missing coordinates or height")
    ep = assign(ends, ids, m)
    y = pd.read_csv(raw, usecols=["datetime", "param_short", *ids])
    y.index = pd.to_datetime(y.pop("datetime").astype(str), format="%Y%m%d%H%M")
    if not y.index.is_unique or not y.pop("param_short").eq("fkl010h0").all():
        raise ValueError("wrong station archive")
    speed, quality = screened(y.loc[pd.to_datetime(ends), ids].to_numpy(dtype="f4"), ep)
    e, n = m.e_coord.to_numpy(), m.n_coord.to_numpy()
    with np.load(grid) as g:
        j, i = indices(
            dict(context=mask["context"], x=g["x"], y=g["y"]),
            dict(excluded=excluded, ids=ids, e=e, n=n),
        )
    ground = (m.height_on_roof.eq(0) & m.height_ag.eq(10)).to_numpy()
    return dict(
        ids=ids,
        ending_utc=ends,
        episode=ep,
        speed=speed,
        quality=quality,
        station=m.nat_abbr.to_numpy(dtype=str),
        installation=m.installation_id.to_numpy(),
        e=e,
        n=n,
        row=j,
        col=i,
        ground=ground,
        height=m.height_ag.to_numpy(),
        roof=m.height_on_roof.to_numpy(),
        corrected_sha=CORRECTED,
        installations_sha=MASTS,
        calendar_sha=CALENDAR,
    )


def summarize(d):
    year = (d["ending_utc"] - HOUR).astype("datetime64[Y]").astype(int) + 1970
    rows = []
    for yr in np.unique(year):
        use = year == yr
        y = d["speed"][use]
        q = d["quality"][use]
        ix = d["episode"][use]
        good = np.isfinite(y)
        annual, balanced, _ = annual_sets(d["ending_utc"][use], good)
        for j, site in enumerate(d["ids"]):
            active = good[:, j]
            k = np.unique(ix[active, j])
            rows.append(
                dict(
                    year=yr,
                    site=site,
                    n=active.sum(),
                    coverage=active.mean(),
                    annual90=annual[j],
                    monthly90=balanced[j],
                    episodes=len(k),
                    ground_reports=d["ground"][ix[active, j]].sum(),
                    undated=(q[:, j] == 1).sum(),
                    missing=(q[:, j] == 2).sum(),
                    zeros=(q[:, j] == 3).sum(),
                    outside=(q[:, j] == 4).sum(),
                    strong=(y[:, j] > 8).sum(),
                    cell_count=len(set(zip(d["row"][k], d["col"][k]))),
                )
            )
    table = pd.DataFrame(rows)
    table.to_csv("sites.csv", index=False)
    print(
        table.groupby("year")[["n", "ground_reports", "annual90", "monthly90", "zeros", "strong"]]
        .sum()
        .to_string()
    )


def run(h, mode):
    if mode not in ("pilot", "archive"):
        raise ValueError("expected pilot or archive")
    d = build(h, mode == "pilot")
    check_opening(h, d)
    compare(h, d, 2020)
    if mode == "archive":
        with np.load("../pilot/panel.npz") as f:
            rows = np.searchsorted(d["ending_utc"], f["ending_utc"])
            for k, v in d.items():
                np.testing.assert_array_equal(
                    f[k], v[rows] if k in ("episode", "ending_utc", "speed", "quality") else v
                )
        for year in (2019, 2023):
            compare(h, d, year)
        summarize(d)
    save(Path("panel.npz"), **d)


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
