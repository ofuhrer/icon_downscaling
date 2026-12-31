"""Measure empirical calibration weight and field changes over the untapered LV95 interior."""

from pathlib import Path
import os
import sys

import netCDF4 as nc
import numpy as np
from scipy.ndimage import map_coordinates

from .analysis import field
from .audit import inspect
from .conditional import PRIOR, coordinates
from .conditional_grid import CASES, hours, table_for
from .daily import sealed
from .daily_product import published
from .holdout import SOURCE
from .produce import digest
from .replay import save
from .retain_holdout import HICAR

REV = "12819e2aa89f3cb2d63501ca2a9554b30de077de"
GROUPS = ["interior", "high", "valley", "prior_majority", "control_above8"]
METRICS = [
    "n",
    "weight",
    "prior_majority",
    "target_change",
    "change",
    "abs_change",
    "above_before",
    "above_after",
    "vector_change",
    "above_one",
]
JOBS = {
    6034839: ("2020-02-11", "pilot"),
    6034841: ("2020-02-11", "day"),
    6034842: ("2020-07-15", "day"),
    6034849: ("2023-01-01", "day"),
}


def summarize(count, mean, raw, tpi, target, interior, base, trial):
    """Sum cell diagnostics without interpreting a model output as an observation."""
    speed, u, v = base
    alt, x, y = trial
    if (
        any(
            a.shape != interior.shape or not np.isfinite(a).all()
            for a in (mean, raw, tpi, target, *base, *trial)
        )
        or (count < 0).any()
    ):
        raise ValueError("incomplete fields")
    xyz = coordinates(mean, raw, tpi)
    weight = map_coordinates(count.astype(float) / (count + PRIOR), xyz, order=1, mode="nearest")
    if not np.isfinite(weight).all() or weight.min() < 0 or weight.max() > 1:
        raise ValueError("invalid empirical weight")
    change = alt - speed
    fields = [
        weight,
        weight < 0.5,
        target - mean,
        change,
        abs(change),
        speed > 8,
        alt > 8,
        np.hypot(x - u, y - v),
        abs(change) > 1,
    ]
    rows = []
    for sel in (
        interior,
        interior & (tpi > 50),
        interior & (tpi < -50),
        interior & (weight < 0.5),
        interior & (speed > 8),
    ):
        rows.append([sel.sum(), *(a[sel].sum(dtype=float) for a in fields)])
    return np.array(rows)


def run(root, job):
    day, mode = JOBS[job]
    ix = hours(mode)
    cycle_id, block_id, _, expected = CASES[day]
    folder = root / "hybrid" / f"conditional-{job}"
    cycle = root / "data" / f"cycle-{cycle_id}"
    base, _, ident = published(root / "hybrid" / f"block-{block_id}")
    (marker,) = (folder / "result").glob("*.nc.ready")
    trial = marker.with_suffix("")
    meta, tid = inspect(trial)
    table, sha = table_for(root / "hybrid-12819e2", day)
    target = folder / "target.npz"
    grid = root / "hybrid/withhold-6033154/grid.npz"
    post = sealed(cycle, "posterior")
    raw = sealed(cycle, "cycle")
    if (
        ident[:2] != (SOURCE, HICAR)
        or tid != (REV, *ident[1:])
        or meta["kind"] != "conditional_trial"
        or digest(base) != expected
        or digest(target) != meta["inputs"][-4]
        or digest(grid) != "97ba3b2e9cb22a2cf6b2e18f4c00dd5ae34c312686adfe4cbb01d8102d137f07"
    ):
        raise ValueError("wrong national analysis")
    with (
        np.load(sealed(folder, "sample")) as s,
        np.load(target) as t,
        np.load(grid) as g,
        np.load(post) as p,
        np.load(raw) as w,
        nc.Dataset(base) as a,
        nc.Dataset(trial) as b,
    ):
        if (
            s["product_sha"] != digest(trial)
            or s["target_sha"] != digest(target)
            or t["table_sha"] != sha
            or t["posterior_sha256"] != digest(post)
            or p["inputs"][0] != digest(raw)
            or p["inputs"][3] != digest(grid)
        ):
            raise ValueError("changed trial source")
        for k in ("x", "y"):
            np.testing.assert_array_equal(field(b[k]), p[k])
            np.testing.assert_array_equal(g[k], p[k])
        np.testing.assert_array_equal(field(a["time"])[ix], field(b["time"]))
        np.testing.assert_array_equal(t["ending_utc"], w["ending_utc"][ix])
        np.testing.assert_array_equal(t["ending_utc"], p["ending_utc"][ix])
        interior = field(b["station_support"]) == 1
        if interior.sum() != 1372000:
            raise ValueError("wrong interior")
        tpi = g["TOPO_TPI_2000M"]
        parent = w["NWP_WSPEED_10M_AV"][ix, len(w["ids"]) :].reshape(len(ix), 265, 370)
        mean = p["speed"][ix].astype(float)
        corrected = t["speed_m_s"].astype(float)
        rows = []
        for i, k in enumerate(ix):
            weather = parent[i].repeat(4, 0).repeat(4, 1)
            rows.append(
                summarize(
                    table[2],
                    mean[i],
                    weather,
                    tpi,
                    corrected[i],
                    interior,
                    [field(a[var], int(k)) for var in ("speed", "u", "v")],
                    [field(b[var], i) for var in ("speed", "u", "v")],
                )
            )
        save(
            Path("sample.npz"),
            groups=GROUPS,
            metrics=METRICS,
            job=job,
            day=day,
            ending=t["ending_utc"],
            sums=np.stack(rows),
            product_sha=s["product_sha"],
            table_sha=sha,
            revision=os.environ["COORDINATOR_COMMIT"],
        )
        print(day, mode, "bytes", trial.stat().st_size, flush=True)
        for group, values in zip(GROUPS, np.sum(rows, 0), strict=True):
            print(group, int(values[0]), np.round(values[1:] / max(values[0], 1), 6).tolist())


if __name__ == "__main__":
    run(Path(sys.argv[1]), int(sys.argv[2]))
