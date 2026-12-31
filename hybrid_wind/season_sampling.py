"""Backtest estimation of period means using whole-day samples and complete point controls."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .corridor_transfer_score import PAIRS
from .produce import digest
from .quarter_scores import episodes
from .verification_plan import annual_sets


def draws(strata, k, trials=5000, seed=2019):
    """Expand simple random samples without replacement independently by stratum."""
    rng = np.random.default_rng(seed)
    if strata.ndim != 1 or k < 1 or trials < 1 or not len(strata):
        raise ValueError("invalid sampling design")
    weights = np.zeros((trials, len(strata)))
    for label in np.unique(strata):
        days = np.flatnonzero(strata == label)
        if len(days) < k:
            raise ValueError("stratum too small")
        pick = np.argpartition(rng.random((trials, len(days))), k - 1, axis=1)[:, :k]
        weights[np.arange(trials)[:, None], days[pick]] = len(days) / k
    return weights


def daily(v):
    return v.reshape(-1, 24, v.shape[1]).sum(1, dtype="f8")


def estimate(obs, target, weights, proxy=None):
    """Estimate each site's signed mean error and hourly MAE. Preserve observation gaps."""
    if (
        obs.ndim != 2
        or target.shape != obs.shape
        or weights.ndim != 2
        or len(obs) != weights.shape[1] * 24
        or not np.isfinite(weights).all()
        or (weights < 0).any()
        or (proxy is not None and proxy.shape != obs.shape)
    ):
        raise ValueError("misaligned day sample")
    good = np.isfinite(obs)
    if not good.any(0).all() or not np.isfinite(target[good]).all():
        raise ValueError("incomplete target")
    err = np.where(good, target.astype(float) - obs, 0.0)
    if proxy is None:
        n = weights @ daily(good)

        def apply(v):
            return np.divide(
                weights @ daily(v), n, out=np.full_like(n, np.nan, dtype=float), where=n > 0
            )

        return apply(err), apply(abs(err))
    if not np.isfinite(proxy[good]).all():
        raise ValueError("incomplete proxy")
    aux = np.where(good, proxy.astype(float) - obs, 0.0)
    n = good.sum(0)

    def correct(x, control):
        return (control.sum(0) + weights @ daily(x - control)) / n

    return correct(err, aux), correct(abs(err), abs(aux))


def summarize(population, obs, target, proxies, strata, k):
    weights = draws(strata, k)
    truth, hourly = estimate(obs, target, np.ones((1, len(strata))))
    simple = estimate(obs, target, weights)
    use = np.isfinite(simple[0]).all(1)
    if not use.any():
        raise ValueError("no common complete draws")
    rows = []
    for name, proxy in dict(sample=None, **proxies).items():
        bias, hour = simple if proxy is None else estimate(obs, target, weights, proxy)
        bias, hour = bias[use], hour[use]
        # Only the signed site mean and hourly MAE admit the linear difference estimator.
        # Report the bias of the absolute-of-mean statistic separately.
        change = abs(bias).mean(1) - abs(truth).mean()
        rows.append(
            dict(
                population=population,
                method=name,
                days=k * len(np.unique(strata)),
                sites=obs.shape[1],
                draws=len(weights),
                usable=use.sum(),
                site_mae=abs(bias - truth).mean(),
                site_rmse=np.sqrt(np.mean((bias - truth) ** 2)),
                mean_score_bias=change.mean(),
                mean_score_mae=abs(change).mean(),
                hourly_score_mae=abs(hour.mean(1) - hourly.mean()).mean(),
                q025=np.quantile(change, 0.025),
                q975=np.quantile(change, 0.975),
            )
        )
    return rows


def run(h):
    pa = h / "corridor-transfer-8893511/predictions-2019.npz"
    pb = h / "series-6035650-4fca3cc/paired.npz"
    if digest(pa) != PREDICTIONS[2019] or digest(pb) != PAIRS:
        raise ValueError("changed annual controls or selected grid runs")
    with np.load(pa) as p, np.load(pb) as b:
        ends = p["ending"]
        np.testing.assert_array_equal(
            ends, np.arange("2019-01-01T01", "2020-01-01T01", dtype="datetime64[h]")
        )
        _, keep, _ = annual_sets(ends, np.isfinite(p["obs"]))
        if keep.sum() != 31:
            raise ValueError("unexpected monthly sample")
        rows = []
        months = (ends[::24] - np.timedelta64(1, "h")).astype("datetime64[M]")
        controls = {k: p[k][:, keep] for k in ("mlwind", "blend")}
        for k in (1, 2, 4):
            rows.extend(
                summarize(
                    "annual_point",
                    p["obs"][:, keep],
                    p["directional"][:, keep],
                    controls,
                    months,
                    k,
                )
            )
        dates = b["ending_utc"]
        episodes(dates)
        ix = np.searchsorted(ends, dates)
        np.testing.assert_array_equal(ends[ix], dates)
        np.testing.assert_array_equal(p["ids"], b["ids"])
        for key in ("obs", "mlwind"):
            np.testing.assert_array_equal(p[key][ix], b[key])
        starts = ix[::24] // 24
        strata = np.r_[0, np.cumsum(np.diff(starts) > 1)]
        if len(starts) != 47 or len(np.unique(strata)) != 5:
            raise ValueError("wrong grid sample")
        for k in (1, 2, 4):
            rows.extend(
                summarize(
                    "47_day_grid",
                    b["obs"][:, keep],
                    b["hybrid"][:, keep],
                    {key: p[key][ix][:, keep] for key in ("mlwind", "blend", "directional")},
                    strata,
                    k,
                )
            )
    result = pd.DataFrame(rows)
    result.to_csv("sampling.csv", index=False)
    print(
        result[
            [
                "population",
                "days",
                "method",
                "usable",
                "site_mae",
                "mean_score_bias",
                "mean_score_mae",
                "hourly_score_mae",
            ]
        ]
        .round(4)
        .to_string(index=False)
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]))
