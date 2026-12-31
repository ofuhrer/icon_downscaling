"""Paired estimates for the two reserved monthly draws, conditional on the reporting population."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .season_budget import SAMPLE, components, expand, groups, read
from .season_sample import (
    MONTHLY,
    WAVES,
    EIGHT_MONTHS,
    REPLICATION,
    REPLICA_BATCHES,
    REPLICA_INTERIM,
)
from .season_sampling import daily
from .verification_plan import annual_sets


def estimate(obs, proxy, ix, target, sizes):
    """Use the exact valid-hour count, with no imputation on unobserved hours."""
    if (
        ix.ndim != 1
        or len(ix) != 48 * len(sizes)
        or len(obs) != 24 * sum(sizes)
        or np.any(np.diff(ix) <= 0)
        or ix.min() < 0
        or ix.max() >= len(obs)
        or not np.all(ix.reshape(-1, 24) % 24 == np.arange(24))
    ):
        raise ValueError("expected ordered whole days")
    strata = np.repeat(np.arange(len(sizes)), sizes)
    np.testing.assert_array_equal(strata[ix[::24] // 24], np.repeat(np.arange(len(sizes)), 2))
    n = np.isfinite(obs).sum(0)
    if not n.all():
        raise ValueError("empty station")
    control = components(obs, proxy)
    sample = components(obs[ix], target)
    values, errors, daily_changes = {}, {}, {}
    for name, x in sample.items():
        changes = daily(x - control[name][ix]) / n
        delta, errors[name] = expand(changes, sizes)
        values[name] = control[name].sum(0) / n + delta
        daily_changes[name] = changes
    return values, errors, daily_changes


def corrected_mse(bias, se):
    """Remove the design variance from the mean square. Do not clip noisy negatives."""
    if bias.shape != se.shape or (se < 0).any() or not np.isfinite(bias + se).all():
        raise ValueError("invalid station error")
    return (bias**2 - se**2).mean()


def align_points(p, year):
    """Mark the excluded end of 2023 missing. Reject any other calendar discrepancy."""
    if year not in (2019, 2023):
        raise ValueError("unexpected transfer year")
    full = np.arange(f"{year}-01-01T01", f"{year + 1}-01-01T01", dtype="datetime64[h]")
    excluded = 2 if year == 2023 else 0
    np.testing.assert_array_equal(p["ending"], full[: len(full) - excluded])
    out = dict(ending=full, ids=p["ids"], tpi=p["tpi"])
    for key in ("obs", "mlwind", "directional", "blend"):
        if p[key].shape != (len(p["ending"]), len(p["ids"])):
            raise ValueError("misaligned station series")
        out[key] = np.pad(p[key], ((0, excluded), (0, 0)), constant_values=np.nan)
    return out


def compare(p, s, days, *, extra=()):
    # Daily strata follow interval starts, including hours ending on the first of a month.
    (year,) = {int(d[:4]) for d in days}
    if not set(days) <= (REPLICATION if year == 2023 else MONTHLY):
        raise ValueError("unexpected monthly dates")
    p = align_points(p, year)
    ends = p["ending"]
    keep = annual_sets(ends, np.isfinite(p["obs"]))[1]
    if keep.sum() != 31:
        raise ValueError("changed verification population")
    hours = (
        np.asarray(sorted(days), dtype="datetime64[D]")[:, None]
        + np.arange(1, 25).astype("timedelta64[h]")
    ).ravel()
    np.testing.assert_array_equal(s["ending"], hours)
    np.testing.assert_array_equal(s["ids"], p["ids"])
    starts = (ends - np.timedelta64(1, "h")).astype("datetime64[M]")
    mask = np.isin(starts, np.unique((hours - np.timedelta64(1, "h")).astype("datetime64[M]")))
    sizes = np.unique(starts[mask][::24], return_counts=True)[1]
    ix = np.searchsorted(ends[mask], hours)
    np.testing.assert_array_equal(ends[mask][ix], hours)
    for k, key in (("obs", "obs"), ("mlwind", "mlwind"), ("directional", "directional_point")):
        np.testing.assert_array_equal(s[key], p[k][mask][ix])
    obs = p["obs"][mask][:, keep].astype(float)
    n = np.isfinite(obs).sum(0)
    observed = np.nanmean(obs, axis=0)
    proxy = p["blend"][mask][:, keep]
    methods = {}
    for label, k in (("dated_blend", "blend"), ("mlwind", "mlwind"), ("point", "directional")):
        values = {key: v.sum(0) / n for key, v in components(obs, p[k][mask][:, keep]).items()}
        methods[label] = (
            values,
            {key: np.zeros_like(n, dtype=float) for key in values},
            {key: np.zeros((len(days), len(n))) for key in values},
        )
    for k in (
        "directional_point",
        "grid_blend",
        "corrected_blend",
        "adjusted",
        "projected",
        *extra,
    ):
        if k in methods:
            raise ValueError("duplicate monthly estimate")
        x = s[k] if s[k].ndim == 2 else s[k][..., 0]
        methods[k] = estimate(obs, proxy, ix, x[:, keep], sizes)
    records, sites = [], []
    for label, (v, se, changes) in methods.items():
        sites.append(
            pd.DataFrame(
                dict(
                    station=p["ids"][keep],
                    tpi=p["tpi"][keep],
                    method=label,
                    n=n,
                    observed=observed,
                    speed=observed + v["bias"],
                    bias_se=se["bias"],
                    hourly_mae_se=se["hourly_mae"],
                    **v,
                )
            )
        )
        for group, use in groups(p["tpi"][keep]).items():
            row = dict(
                group=group, sites=use.sum(), method=label, mae_of_means=abs(v["bias"][use]).mean()
            )
            row["corrected_mse_of_means"] = corrected_mse(v["bias"][use], se["bias"][use])
            for key in ("bias", "hourly_mae", "excess"):
                row[key] = v[key][use].mean()
                row[key + "_se"] = expand(changes[key][:, use].mean(1), sizes)[1]
                if label != "projected":
                    projected, _, base = methods["projected"]
                    row["projected_minus_" + key] = (projected[key] - v[key])[use].mean()
                    row["difference_se_" + key] = expand(
                        (base[key] - changes[key])[:, use].mean(1), sizes
                    )[1]
            records.append(row)
    return pd.DataFrame(records), pd.concat(sites)


def run(root, sample, sha, *, interim=False, replica=False, first_eight=False):
    year = 2023 if replica else 2019
    p = read(root / f"corridor-transfer-8893511/predictions-{year}.npz", PREDICTIONS[year])
    s = read(sample, sha)
    if replica:
        days = REPLICA_BATCHES[0] + REPLICA_BATCHES[1] if first_eight else REPLICATION
        if interim:
            days = REPLICA_INTERIM
    else:
        days = WAVES[0] + WAVES[1] if sha == SAMPLE else MONTHLY
        if interim:
            days = EIGHT_MONTHS
    table, sites = compare(p, s, days)
    table.to_csv("estimates.csv", index=False, mode="x")
    sites.to_csv("stations.csv", index=False, mode="x")
    a, b = (sites[sites.method == k].set_index("station") for k in ("point", "directional_point"))
    print(
        "months", len(days) // 2, "known point bias reconstruction MAE", abs(a.bias - b.bias).mean()
    )
    print(table[table.group == "all"].iloc[:, :8].round(4).to_string(index=False))


if __name__ == "__main__":
    run(
        Path(sys.argv[1]),
        Path(sys.argv[2]),
        sys.argv[3],
        **{
            (): {},
            ("--eight-months",): dict(interim=True),
            ("--replica-eight-days",): dict(replica=True, first_eight=True),
            ("--replica-sixteen-days",): dict(replica=True, interim=True),
            ("--replica",): dict(replica=True),
        }[tuple(sys.argv[4:])],
    )
