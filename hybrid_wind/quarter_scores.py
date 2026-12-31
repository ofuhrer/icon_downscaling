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


def by_site(d, yearly, good):
    """Compare sampled means with observed and point-control means on the full year."""
    from .verification_plan import annual_sets

    ends = yearly["ending_utc"]
    np.testing.assert_array_equal(
        ends, np.arange("2019-01-01T01", "2020-01-01T01", dtype="datetime64[h]")
    )
    np.testing.assert_array_equal(d["ids"], yearly["ids"])
    windows(d["ending_utc"])
    ix = np.searchsorted(ends, d["ending_utc"])
    np.testing.assert_array_equal(ends[ix], d["ending_utc"])
    obs = np.where(good, yearly["obs"], np.nan)
    np.testing.assert_array_equal(d["obs"], obs[ix])
    if not np.isfinite(obs[good]).all():
        raise ValueError("missing reference")
    _, complete, _ = annual_sets(ends, good)
    sample = good[ix]
    frame = dict(
        station=d["ids"],
        tpi_m=d["tpi"],
        monthly90=complete,
        sample_count=sample.sum(0),
        year_count=good.sum(0),
    )

    def record(period, name, y, pred, mask):
        if not np.isfinite(pred[mask]).all():
            raise ValueError("incomplete comparison")

        def mean(values):
            total = np.where(mask, values, 0).sum(0, dtype=float)
            count = mask.sum(0)
            return np.divide(total, count, out=np.full_like(total, np.nan), where=count > 0)

        frame[f"{period}_{name}_mean"] = mean(pred)
        if name != "obs":
            frame[f"{period}_{name}_mae"] = mean(abs(pred - y))

    for name in ("obs", "mlwind", "point_blend", "blend", "hybrid"):
        record("sample", name, d["obs"], d[name], sample)
    for name, pred in (
        ("obs", obs),
        ("mlwind", yearly["mlwind"]),
        ("point_blend", 0.75 * yearly["mlwind"] + 0.25 * yearly["station_rea"]),
    ):
        np.testing.assert_array_equal(d[name], pred[ix])
        record("year", name, obs, pred, good)
    return pd.DataFrame(frame)
