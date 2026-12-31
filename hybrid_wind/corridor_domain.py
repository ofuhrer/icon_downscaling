"""Verify the repeated storm hour and test for grid artefacts over the Swiss interior."""

from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import inspect
from .boundary import GRID
from .conditional_grid import CASES
from .corridor_grid import STATIC, TREES
from .daily import sealed
from .daily_product import published
from .holdout import SOURCE
from .produce import digest
from .retain_holdout import HICAR
from .replay import save

REV = "e57f82b29bdf92cfbaf47bcad67e40954453b834"
JOBS = {"2020-02-11": 6035856, "2020-07-15": 6035857, "2023-01-01": 6035858}
NAMES = ("speed", "u", "v")


def adjacent(keep, a, b):
    """Sum speed jumps along x and y separately at and inside the 4x4 weather cells."""
    if keep.shape != a.shape or a.shape != b.shape or keep.ndim != 2 or keep.dtype != bool:
        raise ValueError("invalid grid")
    result = np.zeros((2, 5))
    for axis in range(2):
        mask = keep.take(np.arange(1, a.shape[axis]), axis) & keep.take(
            np.arange(a.shape[axis] - 1), axis
        )
        cross = (np.arange(1, a.shape[axis]) % 4 == 0).reshape((-1, 1) if axis == 0 else (1, -1))
        da, db = np.abs(np.diff(a, axis=axis)), np.abs(np.diff(b, axis=axis))
        for row, sel in zip(result, (mask & ~cross, mask & cross)):
            row += np.array(
                [
                    sel.sum(),
                    da[sel].sum(dtype=float),
                    db[sel].sum(dtype=float),
                    (da[sel] > 1).sum(),
                    (db[sel] > 1).sum(),
                ]
            )
    return result


def stats(keep, old, new):
    a, u, v = old
    b, x, y = new
    if not all(z.shape == keep.shape and np.isfinite(z).all() for z in (*old, *new)):
        raise ValueError("changed grid or missing value")
    delta = b[keep] - a[keep]
    return np.array(
        [
            keep.sum(),
            delta.sum(dtype=float),
            abs(delta).sum(dtype=float),
            (abs(delta) > 1).sum(),
            (a[keep] > 8).sum(),
            (b[keep] > 8).sum(),
            np.hypot(x[keep] - u[keep], y[keep] - v[keep]).sum(dtype=float),
        ]
    )


def check(root, day, inside, tpi):
    job = JOBS[day]
    work = root / f"hybrid/check-{job}"
    _, block, _, sha = CASES[day]
    base, meta, ident = published(root / f"hybrid/block-{block}")
    (trial,) = (work / "result").glob("*.nc")
    m, key = inspect(trial)
    target = work / "target.npz"
    sample = sealed(work, "sample")
    if (
        digest(base) != sha
        or ident[:2] != (SOURCE, HICAR)
        or key != (REV, *ident[1:])
        or m["kind"] != "bounded_trial"
        or m["hours"] != 24
        or m["inputs"] != [*meta["inputs"][:26], digest(target), *meta["inputs"][-3:]]
    ):
        raise ValueError("changed control or day")
    with np.load(target) as t, np.load(sample) as s:
        if (
            s["product_sha"] != digest(trial)
            or s["revision"] != REV
            or s["target_sha"] != digest(target)
            or t["table_sha"] != TREES
            or t["control_sha"] != sha
            or s["update"] != "bounded_trial"
        ):
            raise ValueError("wrong source")
        np.testing.assert_array_equal(t["ending_utc"], s["ending_utc"])
    if day == "2020-02-11":
        pilot = root / "hybrid/check-6035854"
        path = sealed(pilot, "sample")
        if digest(path) != "6367098e04e6f18ea2c50c4b54352e116d01a54eff326a076ad363a1fc6d5c55":
            raise ValueError("changed first hour")
        with np.load(path) as prev:
            (prior,) = (pilot / "result").glob("*.nc")
            if digest(prior) != prev["product_sha"]:
                raise ValueError("unverified pilot")
        with nc.Dataset(prior) as short, nc.Dataset(trial) as full:
            if len(full.variables) != 14 or set(full.variables) != set(short.variables):
                raise ValueError("wrong variable set")
            for k, v in full.variables.items():
                if v.dimensions[:1] == ("time",):
                    np.testing.assert_array_equal(v[1], short[k][0])
                else:
                    np.testing.assert_array_equal(v[:], short[k][:])
            print("repeated all 14 variables exactly", flush=True)
    rows = []
    edges = []
    with nc.Dataset(base) as a, nc.Dataset(trial) as b:
        for k in ("time", "x", "y", "context_count", "station_support"):
            np.testing.assert_array_equal(field(a[k]), field(b[k]))
        keep = inside & (field(b["station_support"]) == 1)
        for k in range(24):
            old, new = [[field(f[z], k) for z in NAMES] for f in (a, b)]
            rows.append(
                [stats(sel, old, new) for sel in [keep, keep & (tpi > 50), keep & (tpi < -50)]]
            )
            edges.append(adjacent(keep, old[0], new[0]))
    params = dict(
        job=job,
        day=day,
        rows=np.array(rows),
        edges=np.array(edges),
        sample=digest(sample),
        product=digest(trial),
        control=sha,
    )
    save(Path(day + ".npz"), **params)
    for name, s in zip(("Swiss", "high", "valley"), np.sum(rows, axis=0)):
        print(day, name, int(s[0] / 24), np.round(s[1:] / s[0], 6).tolist(), flush=True)
    for name, s in zip(("inside", "across"), np.sum(edges, axis=0)):
        print(day, name, int(s[0] / 24), np.round(s[1:] / s[0], 6).tolist(), flush=True)


def run(root):
    geo = root / "sek2020_v1/grid.npz"
    grid = root / "hybrid/withhold-6033154/grid.npz"
    if digest(geo) != GRID or digest(grid) != STATIC:
        raise ValueError("unverified Swiss grid")
    with np.load(geo) as b, np.load(grid) as g:
        np.testing.assert_array_equal(b["e"], g["x"])
        np.testing.assert_array_equal(b["n"], g["y"])
        for day in JOBS:
            check(root, day, b["swiss"], g["TOPO_TPI_2000M"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))
