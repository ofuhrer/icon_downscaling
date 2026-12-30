"""Paired terrain adjustment metrics on complete development days."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .daily import sealed
from .dense_score import speed_metrics
from .score_directions import angle_error
from .score_pair import spatial_difference
from .produce import digest


def compare(e, n, valid, base, trial, *, pooled=False):
    """Resample 50 km blocks, preserving each site's complete record."""
    if base.shape != trial.shape or valid.shape != base.shape or not valid.any():
        raise ValueError("unpaired data")
    if not np.isfinite((base + trial)[valid]).all():
        raise ValueError("invalid errors")
    hours, sites = np.where(valid)
    if pooled:
        a, b = base[valid], trial[valid]
    else:
        sites = np.unique(sites)
        a, b = [np.nanmean(np.where(valid, x, np.nan)[:, sites], axis=0) for x in (base, trial)]
    out = dict(
        n=len(hours),
        sites=len(np.unique(sites)),
        control=a.mean(),
        normal=b.mean(),
        change=(b - a).mean(),
    )
    x, y = e[sites], n[sites]
    if len(np.unique(np.floor(np.c_[x, y] / 50000), axis=0)) > 1:
        r = spatial_difference(x, y, np.zeros_like(a), b, a)
        out.update(blocks=r["blocks"], low=r["low"], high=r["high"])
    return out


def paired(a, b, ref):
    np.testing.assert_array_equal(a["ending_utc"], b["ending_utc"])
    if (
        len(b["ending_utc"]) != 24
        or a["product_sha"] != b["product_sha"]
        or b["reference_sha"] != digest(ref)
    ):
        raise ValueError("different control or anchor")
    with np.load(ref) as p:
        (original,) = np.flatnonzero(p["ending_utc"] == a["ending_utc"])
    ix = [list(b["ids"]).index(k) for k in a["ids"]]
    flows = [b[k][:, :, ix] for k in ("control", "normal")]
    np.testing.assert_allclose(
        flows[0],
        np.stack([a[k] for k in ("hybrid", "hybrid_u", "hybrid_v")], axis=1),
        atol=2e-5,
        rtol=0,
    )
    y = a["obs"]
    speed, u, v = np.moveaxis(a["measured"], -1, 0)
    valid = np.isfinite(y)
    events = valid & (y > 8)
    vector = np.isfinite(u + v) & a["smn"]
    direction = vector & (np.hypot(u, v) > 1e-6)
    errors, dist, angles = [], [], []
    perf = []
    for key, flow in zip(["control", "normal"], flows):
        z, x, q = np.moveaxis(flow, 1, 0)
        perf.append(dict(method=key, **speed_metrics(y, z)))
        errors.append(abs(z - y))
        dist.append(np.hypot(x - u, q - v))
        direction &= np.hypot(x, q) > 1e-6
    for flow in flows:
        angle = np.full_like(u, np.nan)
        angle[direction] = angle_error(
            flow[:, 1][direction], flow[:, 2][direction], u[direction], v[direction]
        )
        angles.append(angle)
    rest = (np.arange(len(y)) != original)[:, None]
    rows = []
    for name, mask, vals, pooled in [
        ("all", valid, errors, False),
        ("other_hours", valid & rest, errors, False),
        ("high", valid & (a["tpi"] > 50), errors, False),
        ("valley", valid & (a["tpi"] < -50), errors, False),
        ("10m_smn", valid & a["ground"], errors, False),
        ("above8", events, errors, True),
        ("above8_other_hours", events & rest, errors, True),
        ("above8_equal_site", events, errors, False),
        ("vector", vector, dist, True),
        ("vector_other_hours", vector & rest, dist, True),
        ("direction1", direction & (speed >= 1), angles, True),
        ("direction2.5", direction & (speed >= 2.5), angles, True),
    ]:
        if mask.any():
            rows.append(dict(group=name, **compare(a["e"], a["n"], mask, *vals, pooled=pooled)))
    return pd.DataFrame(perf), pd.DataFrame(rows)


def run(folder, day, anchor):
    with np.load(day / "paired.npz") as a, np.load(sealed(folder, "sample")) as b:
        perf, rows = paired(a, b, sealed(anchor, "sample"))
        for k in ("control", "normal"):
            d = b[k + "_diag"]
            if (d[:, 0] > 1e-8).any() or not np.isfinite(d).all():
                raise ValueError("invalid flux diagnostics")
            w = b[k + "_w"]
            print(
                k,
                "peak W, column-hours above 20/40/60, peak 10m, closure",
                w[:, 2].max(),
                w[:, 3:].sum(0),
                b[k + "_speed"][:, 2].max(),
                d[:, 0].max(),
            )
        print(
            "restart max",
            b["restart"].max(),
            "mean and max absolute speed change",
            b["change"][:, 0, 0].mean(),
            b["change"][:, 0, 2].max(),
        )
        print(perf.round(5).to_string(index=False))
        print(rows.round(5).to_string(index=False))
        day_id = str(a["ending_utc"][0])[:10]
        perf.to_csv(day_id + "-events.csv", index=False, mode="x")
        rows.to_csv(day_id + "-paired.csv", index=False, mode="x")


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
