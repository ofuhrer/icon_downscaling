"""Paired site comparisons conditional on the weather in four disjoint windows."""

import numpy as np
import pandas as pd

from .score_directions import angle_error
from .score_pair import spatial_difference
from .vector_control import controls


def windows(ends):
    """Require the same UTC days and hours in the opening month of each quarter."""
    begin = pd.DatetimeIndex(ends) - pd.Timedelta(hours=1)
    if (
        not len(begin)
        or len(begin) % 96
        or not begin.is_monotonic_increasing
        or begin.has_duplicates
    ):
        raise ValueError("expected four ordered windows")
    first = begin[: len(begin) // 4]
    if not first.equals(first.floor("h")) or not np.array_equal(
        first.hour, np.arange(len(first)) % 24
    ):
        raise ValueError("expected complete days")
    for i in range(4):
        expect = first + pd.DateOffset(months=3 * i)
        if (
            not (expect.year == 2019).all()
            or not (expect.month == 1 + 3 * i).all()
            or not expect.equals(begin[i * len(first) : (i + 1) * len(first)])
        ):
            raise ValueError("unbalanced quarterly windows")
    return [("all", slice(None))] + [
        (f"Q{i + 1}", slice(i * len(first), (i + 1) * len(first))) for i in range(4)
    ]


def paired(e, n, valid, trial, control):
    """Aggregate paired losses within sites before resampling whole 50 km tiles."""
    if valid.shape != trial.shape or valid.shape != control.shape or valid.dtype != bool:
        raise ValueError("mismatched paired losses")
    counts = valid.sum(axis=0)
    keep = counts > 0
    if not np.isfinite(e[keep] + n[keep]).all():
        raise ValueError("missing locations")

    def average(loss):
        if not np.isfinite(loss[valid]).all() or (loss[valid] < 0).any():
            raise ValueError("invalid loss")
        return np.where(valid, loss, 0).sum(axis=0, dtype=float)[keep] / counts[keep]

    a, b = average(trial), average(control)
    return dict(
        pairs=counts.sum(),
        sites=len(a),
        hybrid=a.mean(),
        reference=b.mean(),
        **spatial_difference(e[keep], n[keep], np.zeros_like(a), a, b),
    )


def contrasts(d):
    periods = windows(d["ending_utc"])
    rows = []

    def add(metric, method, valid, a, b):
        for period, ix in periods:
            rows.append(
                dict(
                    period=period,
                    metric=metric,
                    control=method,
                    **paired(d["e"], d["n"], valid[ix], a[ix], b[ix]),
                )
            )

    y = d["obs"]
    for name in ["blend", "point_blend", "mlwind"]:
        add("speed", name, np.isfinite(y), abs(d["hybrid"] - y), abs(d[name] - y))
    speed, u, v = np.moveaxis(d["measured"], -1, 0)
    vectors = controls(d["gp"], d["rea_u"], d["rea_v"])
    a, b = d["hybrid_u"], d["hybrid_v"]
    x, z = vectors["blend"]
    valid = np.isfinite(u + v)
    add("vector", "blend", valid, np.hypot(a - u, b - v), np.hypot(x - u, z - v))
    windy = valid & (speed >= 2.5) & (np.hypot(u, v) > 1e-6)
    for p, q in [*vectors.values(), (a, b)]:
        windy &= np.hypot(p, q) > 1e-6

    def angles(p, q):
        loss = np.full(u.shape, np.nan)
        loss[windy] = angle_error(p[windy], q[windy], u[windy], v[windy])
        return loss

    add("degrees_2.5", "blend", windy, angles(a, b), angles(x, z))
    return pd.DataFrame(rows)
