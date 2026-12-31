"""Evaluate an upper speed quantile without changing the directional point forecast."""

from pathlib import Path
import sys
from time import perf_counter

import numpy as np
import pandas as pd

from .annual import paired_changes
from .conditional import HOUR, correct
from .corridor import sample_residuals
from .corridor_events import PREDICTIONS
from .corridor_exposure_score import calendar
from .corridor_score import setup, transfer
from .empirical_limits import inputs
from .envelope import envelope
from .produce import digest
from .replay import save
from .variance import intervals


def fit(x, y, train):
    from sklearn.ensemble import HistGradientBoostingRegressor

    z, residual = sample_residuals(x, y, train)
    return HistGradientBoostingRegressor(
        loss="quantile",
        quantile=0.95,
        max_leaf_nodes=7,
        max_iter=48,
        learning_rate=0.1,
        min_samples_leaf=500,
        early_stopping=False,
        random_state=2020,
    ).fit(z, residual)


def estimate(model, x):
    if x.ndim != 3 or x.shape[-1] != 11 or not np.isfinite(x).all():
        raise ValueError("invalid held-out predictors")
    z = x.reshape(-1, 11)
    start = perf_counter()
    v = model.predict(z)
    print("rows, prediction seconds", len(z), round(perf_counter() - start, 4), flush=True)
    return (z[:, 0] + v).reshape(x.shape[:2])


def candidates(hi, speed, direct, good):
    if (
        any(v.shape != good.shape or not np.isfinite(v).all() for v in (hi, speed, direct))
        or (hi < speed).any()
    ):
        raise ValueError("invalid upper bound inputs")
    upper = np.maximum(speed + 0.01, direct)
    yield "control", hi
    for w in (25, 50, 75, 100):
        yield f"q{w}", hi + (upper - hi) * (w / 100)
    extra = np.maximum(0, upper - hi)
    yield "widen", hi + extra
    # Descriptive comparator only. Match mean added width on common valid rows.
    yield "uniform", hi + extra[good].mean()


def loss(y, lo, hi):
    if (
        lo.shape != y.shape
        or hi.shape != y.shape
        or not np.isfinite(lo + hi).all()
        or np.any((lo < 0) | (hi <= lo))
    ):
        raise ValueError("invalid speed interval")
    return hi - lo + 20 * (np.maximum(lo - y, 0) + np.maximum(y - hi, 0))


def metrics(y, lo, hi, score, mask):
    use = np.isfinite(y) & mask
    above = (y > hi) & use
    strong = (y > 8) & use
    sites = use.any(0)
    return dict(
        n=use.sum(),
        sites=sites.sum(),
        strong=strong.sum(),
        missed=(strong & above).sum(),
        above=above.sum(),
        coverage=((y[use] >= lo[use]) & (y[use] <= hi[use])).mean(),
        width=(hi - lo)[use].mean(),
        score=score[use].mean(),
        site_score=np.nanmean(np.where(use, score, np.nan)[:, sites], axis=0).mean(),
    )


def select(frame):
    """Prefer lower equal-site interval score under pooled development constraints."""
    f = frame.loc[frame.group == "all"].set_index("method")
    base = f.loc["control"]
    ok = (
        (f.missed <= base.missed)
        & (f.width <= 1.05 * base.width)
        & (abs(f.coverage - 0.90) <= max(0.01, abs(base.coverage - 0.90)))
    )
    return f.loc[ok & (f.index != "uniform"), "site_score"].idxmin()


def compare(year, ids, when, obs, tpi, e, n, speed, lo, hi, direct, pilot):
    if not ((lo <= speed) & (speed <= hi)).all():
        raise ValueError("point speed outside control")
    groups = dict(
        all=True, high=tpi > 50, valley=tpi < -50, forecast_over5=speed > 5, forecast_to5=speed <= 5
    )
    rows, changes = [], []
    if not pilot:
        _, full = calendar(year, when, obs)
    ref = loss(obs, lo, hi)
    for method, upper in candidates(hi, speed, direct, np.isfinite(obs)):
        score = loss(obs, lo, upper)
        for key, mask in groups.items():
            rows.append(
                dict(year=year, method=method, group=key, **metrics(obs, lo, upper, score, mask))
            )
        if not pilot and method != "control":
            paired = (
                paired_changes(full(obs * 0), full(score), full(ref), e, n, seed=year)
                .iloc[0]
                .to_dict()
            )
            paired.update(year=year, method=method, metric="site_score")
            changes.append(paired)
    frame = pd.DataFrame(rows)
    print(frame.loc[frame.group == "all"].to_string(index=False))
    frame.to_csv(f"scores-{year}.csv", index=False)
    if not pilot:
        pd.DataFrame(changes).to_csv(f"paired-{year}.csv", index=False)
        if year == 2020:
            print("development choice", select(frame))
    save(
        Path(f"upper-{year}.npz"),
        ids=ids,
        ending=when,
        obs=obs,
        speed=speed,
        lower=lo,
        upper=hi,
        direct=direct,
        tpi=tpi,
    )


def evaluate(h, year, ids, when, z, x, y, training_dates, pilot=False, frozen=None):
    gp, _, folds, ref, features, target = inputs(h, year)
    obs, e, n, rows = target
    mean, raw, tpi = features[:3]
    np.testing.assert_array_equal(when, np.datetime64(f"{year}-01-01T01") + rows * HOUR)
    kind = "development" if year == 2020 else "transfer"
    path = h / f"corridor-{kind}-8893511/predictions-{year}.npz"
    if digest(path) != PREDICTIONS[year]:
        raise ValueError("changed directional forecasts")
    with np.load(path) as a:
        for key, value in dict(ids=ids, ending=when, obs=obs, tpi=tpi, gp=mean, rea=raw).items():
            np.testing.assert_array_equal(a[key], value)
        speed, center = a["directional"], a["expanded"]
    np.testing.assert_array_equal(z[..., 0], mean.astype("f4"))
    np.testing.assert_array_equal(z[..., 1], raw)
    lo, hi, direct = np.full((3, *obs.shape), np.nan)
    covered = np.zeros(len(obs), int)
    with np.load(ref) as base:
        for name, train, hold in folds:
            if pilot and name != "q1":
                continue
            covered[hold] += 1
            args = tuple(v if v.ndim == 1 else v[hold] for v in features)
            dist = correct(base[name], *args)
            np.testing.assert_allclose(gp.moments(*dist)[0], center[hold], rtol=1e-6, atol=1e-7)
            lo[hold], hi[hold] = envelope(*intervals(gp, *dist), center[hold], speed[hold])
            if frozen is None:
                np.testing.assert_array_equal(when, training_dates)
                model = fit(x, y, train)
            else:
                mask, model = frozen
                np.testing.assert_array_equal(mask, train)
            direct[hold] = estimate(model, z[hold])
    if not np.array_equal(covered, folds[0][2] if pilot else np.ones(len(obs))):
        raise ValueError("wrong fold coverage")
    use = covered == 1
    if year == 2020 and not pilot:
        with np.load("../pilot/upper-2020.npz") as p:
            for k, v in dict(ending=when, lower=lo, upper=hi, direct=direct).items():
                np.testing.assert_array_equal(p[k], v[folds[0][2]])
    compare(
        year, ids, when[use], obs[use], tpi, e, n, speed[use], lo[use], hi[use], direct[use], pilot
    )


def run(h, mode):
    import sklearn

    print("scikit-learn", sklearn.__version__, flush=True)
    gp, ids, when, x, y, test, geo = setup(h)
    if mode in ("pilot", "development"):
        evaluate(h, 2020, ids, when, test, x, y, when, pilot=mode == "pilot")
    elif mode == "transfer":
        start = when - HOUR
        train = (start >= np.datetime64("2020-01-08")) & (start < np.datetime64("2020-12-31T22"))
        if train.sum() != 8590:
            raise ValueError("wrong training window")
        model = fit(x, y, train)
        for year in (2019, 2023):
            times, z, _ = transfer(h, year, ids, geo, gp)
            evaluate(h, year, ids, times, z, x, y, when, frozen=(train, model))
    else:
        raise ValueError("expected pilot, development or transfer")


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
