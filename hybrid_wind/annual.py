"""Score a complete frozen 2019 comparison and quantify paired sampling variability."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .dense_score import speed_metrics
from .holdout import MODEL, PLAN, SOURCE
from .holdout_score import assemble, score
from .produce import digest
from .verification_plan import annual_sets

METHODS = ("mlwind", "station_rea", "point_blend", "rea", "gp", "blend", "hybrid")


def sampling_weights(e, n, days, draws, seed):
    """Cross independent 50 km tile draws with common circular seven-day draws."""
    tiles = np.floor(np.column_stack([e, n]) / 50000)
    blocks, index = np.unique(tiles, axis=0, return_inverse=True)
    k = len(blocks)
    if k < 2 or days < 14 or not np.isfinite(tiles).all():
        raise ValueError("insufficient space or time blocks")
    rng = np.random.default_rng(seed)
    spatial = rng.multinomial(k, np.full(k, 1 / k), size=draws)[:, index.ravel()]
    first = rng.integers(days, size=(draws, (days + 6) // 7))
    seq = (first[:, :, None] + np.arange(7)).reshape(draws, -1)[:, :days] % days
    temporal = np.zeros((draws, days))
    np.add.at(temporal, (np.arange(draws)[:, None], seq), 1)
    return spatial, temporal, k


def paired_changes(y, trial, control, e, n, *, draws=5000, seed=2019):
    """Hybrid minus comparator. Recompute means inside each paired resample."""
    valid = np.isfinite(y)
    if (
        y.shape != trial.shape
        or y.shape != control.shape
        or len(y) % 24
        or y.shape[1] != len(e)
        or not valid.any(0).all()
        or not np.isfinite(trial[valid]).all()
        or not np.isfinite(control[valid]).all()
    ):
        raise ValueError("incomplete paired comparison")
    days = len(y) // 24
    s, t, k = sampling_weights(e, n, days, draws, seed)

    def daily(a):
        return a.reshape(days, 24, -1).sum(axis=1, dtype="f8")

    count = daily(valid)
    total = t @ count
    if np.any(total == 0):
        raise ValueError("empty site in temporal resample")

    def losses(x):
        err = np.where(valid, x.astype(float) - y, 0)
        bias = daily(err)
        mae = daily(abs(err))
        return (
            mae.sum(0) / count.sum(0),
            abs(bias.sum(0)) / count.sum(0),
            (t @ mae) / total,
            abs(t @ bias) / total,
        )

    a, b = losses(trial), losses(control)
    rows = []
    for i, name in enumerate(["hourly_mae", "annual_mean_mae"]):
        diff = a[i] - b[i]
        sample = (s * (a[i + 2] - b[i + 2])).sum(1) / s.sum(1)
        lo, hi = np.quantile(sample, [0.025, 0.975])
        rows.append(
            dict(
                metric=name,
                tiles=k,
                days=days,
                draws=draws,
                seed=seed,
                sites=len(e),
                better=(diff < 0).sum(),
                change=diff.mean(),
                low=lo,
                high=hi,
            )
        )
    return pd.DataFrame(rows)


def join(days, ends, good):
    """Require one ordered paired sample per UTC day, including the last midnight."""
    fixed = (
        "ids",
        "excluded",
        "e",
        "n",
        "tpi",
        "ground",
        "ground_all",
        "smn",
        "model_sha",
        "plan_sha",
        "source",
    )
    series = (
        *METHODS,
        "obs",
        "measured",
        "rea_u",
        "rea_v",
        "hybrid_u",
        "hybrid_v",
        "lower",
        "upper",
        "loo_factor",
    )
    if not days or len(days) * 24 != len(ends):
        raise ValueError("missing or extra days")
    out = {k: days[0][k] for k in fixed}
    for i, d in enumerate(days):
        for k in fixed:
            np.testing.assert_array_equal(d[k], out[k])
        ix = slice(i * 24, (i + 1) * 24)
        np.testing.assert_array_equal(d["ending_utc"], ends[ix])
        np.testing.assert_array_equal(np.isfinite(d["obs"]), good[ix])
        for k in series:
            shape = (24,) if k == "loo_factor" else good[ix].shape
            if k == "measured":
                shape += (3,)
            if d[k].shape != shape or (
                k not in ("obs", "measured") and not np.isfinite(d[k]).all()
            ):
                raise ValueError(f"invalid daily field {k}")
    out.update({k: np.concatenate([d[k] for d in days]) for k in series})
    return dict(out, ending_utc=ends)


def check_folders(files, ends):
    if (
        list(files) != ["sample", "vectors"]
        or len(files) != 365
        or files.isna().any().any()
        or files["sample"].nunique() != 365
    ):
        raise ValueError("need 365 distinct daily station samples")
    if files["vectors"].nunique() == 365:
        return
    months = (ends[::24] - np.timedelta64(1, "h")).astype("datetime64[M]")
    if (
        files["vectors"].nunique() != 12
        or (files.groupby(months)["vectors"].nunique() != 1).any()
        or not all((Path(v) / "sample.npz").is_file() for v in files["vectors"].unique())
    ):
        raise ValueError("need one observation folder per UTC day or per calendar month")


def run(root, plan, manifest):
    if digest(plan) != PLAN:
        raise ValueError("expected the frozen 2019 plan")
    with np.load(plan) as p:
        ends, good = p["ending_utc"], p["good"]
        np.testing.assert_array_equal(
            ends, np.arange("2019-01-01T01", "2020-01-01T01", dtype="datetime64[h]")
        )
        annual, balanced, _ = annual_sets(ends, good)
        np.testing.assert_array_equal(annual, p["annual"])
        np.testing.assert_array_equal(balanced, p["balanced"])
    files = pd.read_csv(manifest)
    check_folders(files, ends)
    days = [
        assemble(root, plan, Path(a), Path(b)) for a, b in files.itertuples(index=False, name=None)
    ]
    d = join(days, ends, good)
    if d["model_sha"] != MODEL or d["source"] != SOURCE:
        raise ValueError("candidate changed")
    paired = {
        "site": d["ids"],
        "hours": good.sum(0),
        "annual90": annual,
        "monthly90": balanced,
        "ground10": d["ground_all"],
        "tpi": d["tpi"],
    }
    for k in ("obs", *METHODS):
        paired[k] = np.nanmean(np.where(good, d[k], np.nan), axis=0, dtype="f8")
    rows = []
    comparisons = []
    for group, mask in (
        ("all", np.ones_like(annual)),
        ("annual90", annual),
        ("monthly90", balanced),
    ):
        changes = paired_changes(
            d["obs"][:, mask], d["hybrid"][:, mask], d["blend"][:, mask], d["e"][mask], d["n"][mask]
        )
        rows.append(changes.assign(group=group))
        for k in METHODS:
            comparisons.append(
                dict(
                    group=group,
                    method=k,
                    sites=mask.sum(),
                    **speed_metrics(d["obs"][:, mask], d[k][:, mask]),
                )
            )
    pd.DataFrame(comparisons).to_csv("coverage_groups.csv", index=False, mode="x")
    score(d)
    pd.DataFrame(paired).to_csv("station_means.csv", index=False, mode="x")
    pd.concat(rows).to_csv("hybrid_minus_blend.csv", index=False, mode="x")


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
