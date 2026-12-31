"""Test annual changes with the same station hours and daily draws in both years."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .monthly_estimates import estimate
from .monthly_sensitivity import SHA, half_samples
from .season_budget import expand, read
from .season_sample import MONTHLY, REPLICATION
from .season_sampling import draws, estimate as weighted_estimate
from .verification_plan import annual_sets


def align(a, b):
    """Leave the two embargoed hours missing in both calendars for day expansion."""
    np.testing.assert_array_equal(a["ids"], b["ids"])
    np.testing.assert_array_equal(a["tpi"], b["tpi"])
    for p, y, n in ((a, 2019, 8760), (b, 2023, 8758)):
        np.testing.assert_array_equal(p["ending"], np.datetime64(f"{y}-01-01T01") + np.arange(n))
        if p["obs"].shape != (n, len(a["ids"])):
            raise ValueError("misaligned observations")
    usable = np.zeros_like(a["obs"], dtype=bool)
    usable[:-2] = np.isfinite(a["obs"][:-2]) & np.isfinite(b["obs"])
    keep = annual_sets(a["ending"], usable)[1]
    hours = []
    for p, days in ((a, MONTHLY), (b, REPLICATION)):
        t = (np.asarray(sorted(days), dtype="datetime64[h]")[:, None] + np.arange(1, 25)).ravel()
        ix = np.searchsorted(p["ending"], t)
        np.testing.assert_array_equal(p["ending"][ix], t)
        hours.append(ix)
    np.testing.assert_array_equal(*hours)
    months = (a["ending"][::24] - np.timedelta64(1, "h")).astype("datetime64[M]")
    return usable, keep, hours[0], np.unique(months, return_counts=True)[1]


def masked(x, valid):
    if x.shape[1:] != valid.shape[1:] or len(valid) - len(x) not in (0, 2) or valid[len(x) :].any():
        raise ValueError("invalid missing-hour padding")
    out = np.full(valid.shape, np.nan)
    use = valid[: len(x)]
    out[: len(x)][use] = x[use]
    if not np.isfinite(out[valid]).all():
        raise ValueError("missing matched value")
    return out


def sampled_change(obs, proxies, targets, ix, sizes):
    """Pair before estimating variance because the calendar draw is shared."""
    if len(obs) != 2 or not np.array_equal(np.isfinite(obs[0]), np.isfinite(obs[1])):
        raise ValueError("unpaired hours")
    left, right = [
        estimate(y, p, ix, t, sizes) for y, p, t in zip(obs, proxies, targets, strict=True)
    ]
    err = right[0]["bias"] - left[0]["bias"]
    days = right[2]["bias"] - left[2]["bias"]
    _, se = expand(days, sizes)
    return err, se, days


def sensitivity(obs, target, proxy, weights, benchmarks):
    """Compare complete-year scores with repeated paired draws of whole days."""
    if len(obs) != 2 or not np.array_equal(np.isfinite(obs[0]), np.isfinite(obs[1])):
        raise ValueError("unpaired hours")

    def change(series):
        a, b = series
        return np.nanmean(b - a, 0)

    truth = change(target) - change(obs)
    actual = abs(truth).mean()
    a, b = [
        weighted_estimate(y, t, weights, p)[0] for y, t, p in zip(obs, target, proxy, strict=True)
    ]
    diff = b - a
    scores = abs(diff).mean(1)
    lo, hi = np.quantile(scores, [0.025, 0.975])
    row = dict(
        draws=len(weights),
        exact=actual,
        average=scores.mean(),
        low=lo,
        high=hi,
        site_mae=abs(diff - truth).mean(),
        score_mae=abs(scores - actual).mean(),
    )
    for k, series in benchmarks.items():
        score = abs(change(series) - change(obs)).mean()
        row[k + "_exact"] = score
        row[k + "_win_fraction"] = (scores < score).mean()
    return row


def run(h, products=None):
    points = [
        read(h / f"corridor-transfer-8893511/predictions-{y}.npz", PREDICTIONS[y])
        for y in (2019, 2023)
    ]
    for point in points:
        point["point_blend"] = 0.75 * point["mlwind"] + 0.25 * point["rea"]
    valid, keep, ix, sizes = align(*points)
    print("matched reports, sites, retained reports", valid.sum(), keep.sum(), valid[:, keep].sum())

    def fields(k):
        return [masked(p[k], valid)[:, keep] for p in points]

    obs = fields("obs")
    obs_delta = np.nanmean(obs[1] - obs[0], 0)
    ids = points[0]["ids"][keep]
    sites = pd.DataFrame(dict(station=ids, hours=valid[:, keep].sum(0), observed_change=obs_delta))
    rows = []

    def report(method, err, se=None, days=None, truth=None):
        sites[method] = err
        row = dict(method=method, change_mae=abs(err).mean(), signed_error=err.mean())
        if days is not None:
            draws = half_samples(err, days, sizes)
            loss = abs(draws).mean(1)
            sites[method + "_se"] = se
            row.update(
                median_site_se=np.median(se),
                signed_se=expand(days.mean(1), sizes)[1],
                half_low=np.quantile(loss, 0.025),
                half_high=np.quantile(loss, 0.975),
            )
        if truth is not None:
            row.update(
                reconstruction_mae=abs(err - truth).mean(),
                within_two_se=(abs(err - truth) <= 2 * se).sum(),
            )
        rows.append(row)

    report("constant", -obs_delta)
    annual = []
    for k in ("rea", "mlwind", "point_blend", "blend", "directional"):
        x, y = fields(k)
        for year, wind, measured in zip((2019, 2023), (x, y), obs, strict=True):
            error = wind - measured
            annual.append(
                dict(
                    year=year,
                    method=k,
                    hourly_mae=np.nanmean(abs(error), 0).mean(),
                    mean_mae=abs(np.nanmean(error, 0)).mean(),
                    mean_bias=np.nanmean(error, 0).mean(),
                )
            )
        exact = np.nanmean(y - x, 0) - obs_delta
        report(k, exact)
        if k == "directional":
            for proxy in ("blend", "mlwind"):
                report(
                    f"point_from_{proxy}",
                    *sampled_change(obs, fields(proxy), [x[ix], y[ix]], ix, sizes),
                    truth=exact,
                )
    pd.DataFrame(annual).to_csv("annual.csv", index=False, mode="x")
    checks = []
    strata = np.repeat(np.arange(12), sizes)
    controls = {k: fields(k) for k in ("mlwind", "point_blend", "blend", "rea")}
    for k in (2, 4, 8, 16):
        weights = draws(strata, k, trials=5000, seed=2023)
        for name in ("blend", "mlwind"):
            result = sensitivity(obs, fields("directional"), controls[name], weights, controls)
            checks.append(dict(days_per_year=k * 12, proxy=name, **result))
    pd.DataFrame(checks).to_csv("sampling.csv", index=False, mode="x")
    if products is not None:
        old, new, sha = products
        samples = [read(Path(old), SHA), read(Path(new), sha)]
        for p, s in zip(points, samples, strict=True):
            np.testing.assert_array_equal(p["ids"], s["ids"])
            for k, key in (
                ("ending", "ending"),
                ("obs", "obs"),
                ("directional", "directional_point"),
                ("mlwind", "mlwind"),
            ):
                np.testing.assert_array_equal(p[k][ix], s[key])
        for k in ("grid_blend", "projected"):
            target = [s[k][:, keep, 0] for s in samples]
            for proxy in ("blend", "directional", "mlwind"):
                report(f"{k}_from_{proxy}", *sampled_change(obs, fields(proxy), target, ix, sizes))
    sites.to_csv("site_changes.csv", index=False, mode="x")
    summary = pd.DataFrame(rows)
    summary.to_csv("changes.csv", index=False, mode="x")
    print(summary.round(5).to_string(index=False))


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2:] or None)
