"""Measure date-sampling error within one complete year of paired point controls."""

import numpy as np
import pandas as pd


def designs(days, draws=5000, seed=2019):
    """Use common dates across stations and methods. Expand each stratum to its length."""
    np.testing.assert_array_equal(days, np.arange("2019", "2020", dtype="datetime64[D]"))
    month = days.astype("datetime64[M]") - np.datetime64("2019-01")
    month = month.astype(int)
    first = np.r_[True, np.diff(month) != 0] & (month % 3 == 0)
    yield "first_days", first[None].astype(float)
    rng = np.random.default_rng(seed)
    for name, strata, count in (
        ("quarterly", month // 3, 1),
        ("monthly", month, 1),
        ("four_per_month", month, 4),
    ):
        weights = np.zeros((draws, len(days)))
        for s in np.unique(strata):
            ix = np.flatnonzero(strata == s)
            rank = rng.random((draws, len(ix)))
            chosen = ix[np.argpartition(rank, count - 1, axis=1)[:, :count]]
            weights[np.arange(draws)[:, None], chosen] = len(ix) / count
        yield name, weights


def changes(obs, trial, base, weights):
    """Difference of equal-site MAEs. Exclude draws missing any prespecified site."""
    if (
        obs.ndim != 2
        or obs.shape != trial.shape
        or obs.shape != base.shape
        or weights.ndim != 2
        or weights.shape[1] * 24 != len(obs)
        or not np.isfinite(weights).all()
        or (weights < 0).any()
    ):
        raise ValueError("invalid paired day sample")
    ok = np.isfinite(obs)
    if not np.isfinite(trial[ok]).all() or not np.isfinite(base[ok]).all():
        raise ValueError("missing predictions")

    def daily(x):
        return x.reshape(-1, 24, x.shape[1]).sum(axis=1, dtype="f8")

    n = weights @ daily(ok)
    keep = (n > 0).all(axis=1)
    if not keep.any():
        raise ValueError("no complete draw")
    n = n[keep]
    w = weights[keep]
    a, b = (np.where(ok, prediction - obs, 0) for prediction in (trial, base))
    hourly = (w @ daily(abs(a) - abs(b))) / n
    means = (abs(w @ daily(a)) - abs(w @ daily(b))) / n
    return dict(hourly_mae=hourly.mean(1), mean_mae=means.mean(1))


def sampling_table(ends, obs, trial, base):
    np.testing.assert_array_equal(
        ends, np.arange("2019-01-01T01", "2020-01-01T01", dtype="datetime64[h]")
    )
    days = (ends[::24] - np.timedelta64(1, "h")).astype("datetime64[D]")
    annual = changes(obs, trial, base, np.ones((1, len(days))))
    rows = []
    for design, weights in designs(days):
        for metric, x in changes(obs, trial, base, weights).items():
            ref = annual[metric].item()
            lo, median, hi = np.quantile(x, [0.025, 0.5, 0.975])
            rows.append(
                dict(
                    design=design,
                    days=np.count_nonzero(weights[0]),
                    sites=obs.shape[1],
                    draws=len(weights),
                    usable=len(x),
                    metric=metric,
                    annual=ref,
                    low=lo,
                    median=median,
                    high=hi,
                    opposite=(x * ref < 0).mean(),
                )
            )
    return pd.DataFrame(rows)
