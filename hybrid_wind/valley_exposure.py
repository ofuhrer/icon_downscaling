"""Stratify the negative-TPI tail by elevation and check the 2020 HICAR benchmark."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .annual import paired_changes
from .boundary import GRID
from .conditional_grid_score import reference
from .conditional_sparse import CONTROL
from .conditional_transfer import CASES
from .daily import sealed
from .dense_score import speed_metrics
from .network_spread import PLAN
from .point_year import PLANS
from .produce import digest
from .strong_ranking import read

ARCHIVE = {
    "annualH": "f07594884244404990fc007bec32f897ff24808b9229c9a4f4cd24a3543853e3",
    "annual-target": "9c8013d1807ef6c52aeb93e259b8370b822652bc3087966b4f11d8fc7841b5a9",
    "annual-prod": "35be03d636eef260ccdc83009d72caa4e6cf417c7213b8c6fa7bac16d352533b",
    "annual-context": "3349af524cc15f8ae216055ea4e651b44307f41212ec764e9096f0ab0c9c9e65",
    "grid": GRID,
}


def groups(tpi, elevation, ground):
    if (
        not np.isfinite(tpi + elevation).all()
        or tpi.shape != ground.shape
        or elevation.shape != ground.shape
    ):
        raise ValueError("unmatched metadata")
    valley = tpi < -50
    return dict(
        all=np.ones_like(valley),
        ground=ground,
        valley=valley,
        upper=valley & (elevation >= 2000),
        lower=valley & (elevation < 2000),
        lower_ground=valley & (elevation < 2000) & ground,
    )


def controls(h, year, y, raw, ids, plan):
    if year != 2020:
        _, source, sha, *_ = CASES[year]
        file = sealed(h / source, "sample")
        if digest(file) != sha:
            raise ValueError("changed annual sample")
        with np.load(file) as a:
            return dict(mlwind=a["mlwind"], blend=0.75 * a["dated"] + 0.25 * raw)
    src = h.parent / "sek2020"
    files = {key: src / (key + ".npz") for key in ARCHIVE}
    if any(digest(files[k]) != v for k, v in ARCHIVE.items()):
        raise ValueError("changed reference")
    result = h / "conditional-check-692984b/year/result.npz"
    if digest(result) != CONTROL:
        raise ValueError("changed blocked correction")
    with (
        np.load(files["grid"]) as g,
        np.load(files["annualH"]) as hc,
        np.load(files["annual-target"]) as a,
        np.load(files["annual-prod"]) as p,
        np.load(result) as b,
    ):
        np.testing.assert_array_equal(g["sites"], a["ids"])
        np.testing.assert_array_equal(p["ids"], a["ids"])
        np.testing.assert_array_equal(a["t"], np.arange(1, 8785))
        np.testing.assert_array_equal(p["t"], a["t"])
        mask = np.isin(a["ids"], ids)
        np.testing.assert_array_equal(a["ids"][mask], ids)
        ix = (b["ending"] - np.datetime64("2020-01-01T01")) // np.timedelta64(1, "h")
        np.testing.assert_array_equal(plan["ending_utc"][ix], b["ending"])
        np.testing.assert_array_equal(np.where(plan["good"][ix], a["obs"][ix][:, mask], np.nan), y)
        np.testing.assert_array_equal(a["rea"][ix][:, mask], raw)
        hic = hc["station"][ix, 0][:, mask].astype(float)
        ml = p["pred"][ix][:, mask]
        for day in ["2020-02-11", "2020-07-15"]:
            d = reference(h, day)
            rows = np.searchsorted(b["ending"], d["ending_utc"])
            np.testing.assert_array_equal(b["ending"][rows], d["ending_utc"])
            np.testing.assert_allclose(hic[rows], d["hicar"], rtol=0, atol=1e-5)
            np.testing.assert_array_equal(ml[rows], d["mlwind"])
        change = []

        def full(arr):
            out = np.full((8784, len(ids)), np.nan)
            out[ix] = arr
            return out

        for name, z in (("hicar", hic), ("mlwind", ml)):
            change.append(
                paired_changes(
                    full(y),
                    full(b["conditional"][..., 0]),
                    full(z),
                    g["sx"][mask],
                    g["sy"][mask],
                    seed=2020,
                ).assign(control=name)
            )
        pd.concat(change).to_csv("paired.csv", mode="x", index=False)
        return dict(mlwind=ml, hicar=hic, blend=b["blend"][..., 0])


def run(h, year):
    y, center, prob, raw, tpi, ids = read(h, year)
    path = h / (
        "quality-747e56d/plan-2020.npz"
        if year == 2020
        else f"quality-reserved-747e56d/plan-{year}.npz"
    )
    if digest(path) != PLANS.get(year, PLAN):
        raise ValueError("wrong plan")
    meta = h / "stations_metadata.csv"
    ctx = h.parent / "sek2020/annual-context.npz"
    if digest(ctx) != ARCHIVE["annual-context"]:
        raise ValueError("changed terrain")
    with np.load(path) as plan, np.load(ctx) as terrain:
        np.testing.assert_array_equal(plan["ids"], ids)
        if digest(meta) != plan["inputs"][-2]:
            raise ValueError("unverified instruments")
        metadata = pd.read_csv(meta).set_index("station", verify_integrity=True).loc[ids]
        ground = (metadata.height_above_ground.eq(10) & metadata.height_on_roof.eq(0)).to_numpy()
        np.testing.assert_array_equal(ground, plan["ground"])
        fields = dict(rea=raw, **controls(h, year, y, raw, ids, plan), conditional=center)
        keys = np.r_[terrain["context"], terrain["ids"]]
        j = pd.Index(keys).get_indexer(ids)
        if min(j) < 0:
            raise ValueError("missing terrain")
        np.testing.assert_array_equal(tpi, terrain["TOPO_TPI_2000M"][0, j])
        tpi500 = terrain["TOPO_TPI_500M"][0, j]
        for key, ix in [
            ("dated", np.isin(keys, plan["context"])),
            ("all_context", np.isin(keys, terrain["context"])),
        ]:
            low = terrain["TOPO_TPI_2000M"][0] < -50
            high = terrain["TOPO_DEM"][0] >= 2000
            print(key, ix.sum(), "high negative-TPI cells", np.sum(ix & low & high))
    subsets = groups(tpi, metadata.station_elevation.to_numpy(), ground)
    sites = dict(
        site=ids,
        elevation=metadata.station_elevation.to_numpy(),
        ground=ground,
        tpi=tpi,
        tpi500=tpi500,
        n=np.isfinite(y).sum(0),
        events=(y > 8).sum(0),
        obs=np.nanmean(y, 0),
        expected=np.where(np.isfinite(y), prob, 0).sum(0),
    )
    rows = []
    for name, x in fields.items():
        sites[name] = np.nanmean(np.where(np.isfinite(y), x, np.nan), 0)
        sites[name + "_hits"] = ((y > 8) & (x > 8)).sum(0)
        for label, ix in subsets.items():
            if ix.any():
                rows.append(
                    dict(
                        group=label,
                        method=name,
                        sites=ix.sum(),
                        **speed_metrics(y[:, ix], x[:, ix]),
                    )
                )
    scores = pd.DataFrame(rows)
    scores.to_csv(f"groups-{year}.csv", index=False, mode="x")
    frame = pd.DataFrame(sites)
    frame.to_csv(f"sites-{year}.csv", index=False, mode="x")
    print(
        year, scores[scores.group.isin(["all", "upper", "lower"])].round(4).to_string(index=False)
    )
    print(frame[subsets["upper"]].round(3).to_string(index=False))


if __name__ == "__main__":
    run(Path(sys.argv[1]), int(sys.argv[2]))
