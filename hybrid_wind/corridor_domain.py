"""Verify the repeated storm hour and test for grid artefacts over the Swiss interior."""

import argparse
from pathlib import Path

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
LINEAR_REV = "4d2d260ffedde4ee63abb24c4729bdc91f0eb0b9"
LINEAR_JOBS = {"2020-02-11": 6035950, "2020-07-15": 6035951, "2023-01-01": 6035952}
NAMES = ("speed", "u", "v")


def adjacent(keep, a, b, *, vector=False):
    """Sum absolute speed or vector differences at and inside 4x4 weather cells."""
    expected = (*keep.shape, 2) if vector else keep.shape
    if expected != a.shape or a.shape != b.shape or keep.ndim != 2 or keep.dtype != bool:
        raise ValueError("invalid grid")
    result = np.zeros((2, 5))
    for axis in range(2):
        mask = keep.take(np.arange(1, a.shape[axis]), axis) & keep.take(
            np.arange(a.shape[axis] - 1), axis
        )
        cross = (np.arange(1, a.shape[axis]) % 4 == 0).reshape((-1, 1) if axis == 0 else (1, -1))
        da, db = np.abs(np.diff(a, axis=axis)), np.abs(np.diff(b, axis=axis))
        if vector:
            da, db = (np.hypot(d[..., 0], d[..., 1]) for d in (da, db))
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


def phase(keep, a):
    """Group 250 m edge jumps by offset along the 1 km parent grid."""
    if a.shape != keep.shape or keep.dtype != bool or not np.isfinite(a[keep]).all():
        raise ValueError("invalid phase field")
    sums = np.zeros(4)
    counts = np.zeros(4)
    for axis in (0, 1):
        z = np.moveaxis(a, axis, 0)
        ok = np.moveaxis(keep, axis, 0)
        jumps = np.abs(z[1:] - z[:-1])
        inside = ok[1:] & ok[:-1]
        for k in range(4):
            sel = slice((k - 1) % 4, None, 4)
            sums[k] += jumps[sel][inside[sel]].sum(dtype=float)
            counts[k] += inside[sel].sum()
    if np.any(counts == 0):
        raise ValueError("incomplete offset coverage")
    return sums / counts


def repeated_hour(prior, trial):
    with nc.Dataset(prior) as short, nc.Dataset(trial) as full:
        if len(full.variables) != 14 or set(full.variables) != set(short.variables):
            raise ValueError("wrong variable set")
        for k, v in full.variables.items():
            if v.dimensions[:1] == ("time",):
                np.testing.assert_array_equal(v[1], short[k][0])
            else:
                np.testing.assert_array_equal(v[:], short[k][:])
        print("repeated all 14 variables exactly", flush=True)


def check(root, day, inside, tpi, *, linear=False):
    job = (LINEAR_JOBS if linear else JOBS)[day]
    rev = LINEAR_REV if linear else REV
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
        or key != (rev, *ident[1:])
        or m["kind"] != "bounded_trial"
        or m["hours"] != 24
        or m["inputs"] != [*meta["inputs"][:26], digest(target), *meta["inputs"][-3:]]
    ):
        raise ValueError("changed control or day")
    with np.load(target) as t, np.load(sample) as s:
        if (
            s["product_sha"] != digest(trial)
            or s["revision"] != rev
            or s["target_sha"] != digest(target)
            or t["table_sha"] != TREES
            or t["control_sha"] != sha
            or s["update"] != "bounded_trial"
        ):
            raise ValueError("wrong source")
        if linear:
            if t["weather"] != "linear" or s["weather"] != "linear":
                raise ValueError("different predictors")
            old = root / f"hybrid/check-{JOBS[day]}"
            with np.load(sealed(old, "sample")) as prev, np.load(old / "target.npz") as prior:
                if prev["revision"] != REV or digest(old / "target.npz") != prev["target_sha"]:
                    raise ValueError("changed replicated target")
                for name in (
                    "speed_m_s",
                    "table_sha",
                    "control_sha",
                    "context",
                    "domain_sha256",
                    "support",
                    "posterior_sha256",
                    "ending_utc",
                    "context_count",
                    "lag_fill",
                ):
                    np.testing.assert_array_equal(prior[name], t[name])
        np.testing.assert_array_equal(t["ending_utc"], s["ending_utc"])
    if day == "2020-02-11":
        pilot_id, pilot_sha = (
            (6035949, "60a6bfb004faa44168fc899d130519a1a9ac181fdfc178e3e0e05e7d9c9529dc")
            if linear
            else (6035854, "6367098e04e6f18ea2c50c4b54352e116d01a54eff326a076ad363a1fc6d5c55")
        )
        pilot = root / f"hybrid/check-{pilot_id}"
        path = sealed(pilot, "sample")
        if digest(path) != pilot_sha:
            raise ValueError("changed first hour")
        with np.load(path) as prev:
            (prior,) = (pilot / "result").glob("*.nc")
            if digest(prior) != prev["product_sha"]:
                raise ValueError("unverified pilot")
        repeated_hour(prior, trial)
    rows = []
    edges = []
    phases = []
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
            if linear:
                phases.append([phase(keep, z[0]) for z in (old, new)])
    if linear:
        previous = root / f"hybrid/check-{JOBS[day]}"
        (other,) = (previous / "result").glob("*.nc")
        with np.load(sealed(previous, "sample")) as s, nc.Dataset(other) as f:
            if digest(other) != s["product_sha"]:
                raise ValueError("changed replicated output")
            for k, row in enumerate(phases):
                row.insert(1, phase(keep, field(f["speed"], k)))
    params = dict(
        job=job,
        day=day,
        rows=np.array(rows),
        edges=np.array(edges),
        sample=digest(sample),
        product=digest(trial),
        control=sha,
    )
    if linear:
        params["phase"] = np.array(phases)
    save(Path(day + ".npz"), **params)
    for name, s in zip(("Swiss", "high", "valley"), np.sum(rows, axis=0)):
        print(day, name, int(s[0] / 24), np.round(s[1:] / s[0], 6).tolist(), flush=True)
    for name, s in zip(("inside", "across"), np.sum(edges, axis=0)):
        print(day, name, int(s[0] / 24), np.round(s[1:] / s[0], 6).tolist(), flush=True)


def run(root, *, linear=False):
    geo = root / "sek2020_v1/grid.npz"
    grid = root / "hybrid/withhold-6033154/grid.npz"
    if digest(geo) != GRID or digest(grid) != STATIC:
        raise ValueError("unverified Swiss grid")
    with np.load(geo) as b, np.load(grid) as g:
        np.testing.assert_array_equal(b["e"], g["x"])
        np.testing.assert_array_equal(b["n"], g["y"])
        for day in JOBS:
            check(root, day, b["swiss"], g["TOPO_TPI_2000M"], linear=linear)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--linear", action="store_true")
    args = parser.parse_args()
    run(args.root, linear=args.linear)
