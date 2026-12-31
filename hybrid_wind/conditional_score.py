"""Blocked evaluation of a reporting-network correction on untouched target IDs."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .annual import paired_changes
from .conditional import HOUR, DAYS, blocks, correct, learn
from .dense_score import speed_metrics
from .exceedance import point_fields, probability
from .holdout import MODEL
from .interval_transfer import evaluate
from .network_spread import PLAN
from .portable import Frozen
from .produce import digest
from .replay import save
from .variance import intervals

TRAINING = "ba797daed3cb9232c41be4112c70b1838cbf265105a64cd8a3b070c251564727"


def validate_training(h):
    table = h / "conditional-2dec268/training.npz"
    model = h / "portable-be2fa5e/frozen.npz"
    if (
        not table.with_suffix(".npz.ready").is_file()
        or digest(table) != TRAINING
        or digest(model) != MODEL
    ):
        raise ValueError("changed calibration sample")
    with np.load(table) as f:
        data = dict(f)
    if data["model"] != MODEL or data["plan"] != PLAN or set(data["context"]) & set(data["ids"]):
        raise ValueError("model mismatch or site leakage")
    return data, Frozen(model)


def distributions(gp, speed, raw, mu, sd, calibrated_mu, calibrated_sd):
    low, high = intervals(gp, mu, sd)
    shift = 0.25 * (raw - speed)
    new = gp.moments(calibrated_mu, calibrated_sd)[0]
    return {
        "gp": (speed, low, high, probability(gp, mu, sd, 8.0)),
        "blend": (
            speed + shift,
            (low + shift).clip(min=0),
            (high + shift).clip(min=0),
            probability(gp, mu, sd, 8.0 - shift),
        ),
        "conditional": (
            new,
            *intervals(gp, calibrated_mu, calibrated_sd),
            probability(gp, calibrated_mu, calibrated_sd, 8.0),
        ),
    }


def losses(obs, values):
    speed, lo, hi, pr = values
    if (
        any(k.shape != obs.shape or not np.isfinite(k).all() for k in values)
        or (pr < 0).any()
        or (pr > 1).any()
    ):
        raise ValueError("incomplete comparison")
    valid = np.isfinite(obs)
    event = obs > 8
    freq = abs(np.nanmean(np.where(valid, pr - event, np.nan), axis=0)).mean()
    return dict(
        **speed_metrics(obs, speed),
        **evaluate(obs[valid], lo[valid], hi[valid]),
        brier=((pr[valid] - event[valid]) ** 2).mean(),
        expected=pr[valid].sum(),
        frequency_mae=freq,
    )


def changes(obs, models, e, n, rows, year):
    shape = (8784 if year == 2020 else 8760, obs.shape[1])

    def expand(x):
        a = np.full(shape, np.nan)
        a[rows] = x
        return a

    if np.any(np.diff(rows) <= 0) or min(rows) < 0 or max(rows) >= shape[0]:
        raise ValueError("wrong calendar")
    event = np.where(np.isfinite(obs), obs > 8, np.nan)
    stats = []
    for key in ["blend", "gp"]:
        t = models["conditional"]
        b = models[key]

        def score(f):
            _, lo, hi, _ = f
            return hi - lo + 20 * (np.maximum(lo - obs, 0) + np.maximum(obs - hi, 0))

        for y, trial, ref, metrics in [
            (obs, t[0], b[0], ["speed_mae", "site_mean_mae"]),
            (event, t[3], b[3], [None, "frequency_mae"]),
            (obs * 0, (t[3] - event) ** 2, (b[3] - event) ** 2, ["brier", None]),
            (obs * 0, score(t), score(b), ["interval_score", None]),
        ]:
            table = paired_changes(expand(y), expand(trial), expand(ref), e, n, seed=year)
            for i, name in enumerate(metrics):
                if name:
                    stats.append(table.iloc[[i]].assign(metric=name, control=key))
    return pd.concat(stats)


def report(obs, tpi, models, groups, folder=Path(".")):
    rows = []
    for name, ix in groups.items():
        for terrain, sel in [
            ("all", np.ones(len(tpi), bool)),
            ("high", tpi > 50),
            ("valley", tpi < -50),
        ]:
            keep = sel & np.isfinite(obs[ix]).any(0)
            if not keep.any():
                continue
            for model, values in models.items():
                row = losses(obs[ix][:, keep], tuple(v[ix][:, keep] for v in values))
                rows.append(dict(period=name, group=terrain, method=model, sites=keep.sum(), **row))
    df = pd.DataFrame(rows)
    df.to_csv(folder / "scores.csv", index=False, mode="x")
    print(
        df.iloc[:9][
            [
                "period",
                "group",
                "method",
                "n",
                "mae",
                "mean_error",
                "hits",
                "false",
                "coverage",
                "score",
                "brier",
                "frequency_mae",
            ]
        ]
        .round(5)
        .to_string(index=False)
    )


def run(h, pilot):
    d, gp = validate_training(h)
    obs, tpi, speed, mu, sd, raw, meta = point_fields(h, gp, 2020)
    ids, e, n, rows, year = meta
    np.testing.assert_array_equal(ids, d["ids"])
    np.testing.assert_array_equal(np.datetime64("2020-01-01T01") + rows[:-2], d["ending"])
    if np.isfinite(obs[-2:]).any():
        raise ValueError("unexpected margin observations")
    development = np.isin((d["ending"] - HOUR).astype("datetime64[D]"), DAYS)
    use = development if pilot else np.ones_like(development)
    ix = np.flatnonzero(use)
    obs, speed, mu, sd, raw = (k[ix] for k in [obs, speed, mu, sd, raw])
    corrected_mu = np.full_like(mu, np.nan)
    corrected_sd = np.full_like(sd, np.nan)
    groups = {"both_days" if pilot else "year": np.ones(len(obs), bool)}
    fits = {}
    for train, test in blocks(d["ending"]):
        epoch = test[ix]
        if not epoch.any():
            continue
        name = "q" + str(
            int((d["ending"][test][0] - HOUR).astype("datetime64[M]").astype(int) % 12 // 3) + 1
        )
        table = learn(d, train)
        fits[name] = table
        corrected_mu[epoch], corrected_sd[epoch] = correct(
            table, speed[epoch], raw[epoch], tpi, mu[epoch], sd[epoch]
        )
        groups[name] = epoch
        print(name, train.sum(), epoch.sum(), round(table[2].sum()))
    models = distributions(gp, speed, raw, mu, sd, corrected_mu, corrected_sd)
    fields = dict(
        ending=d["ending"][ix], ids=ids, **{k: np.stack(v, axis=-1) for k, v in models.items()}
    )
    if not pilot:
        with np.load("../pilot/result.npz") as old:
            for k, v in fields.items():
                np.testing.assert_array_equal(old[k], v if k == "ids" else v[development])
        print("all pilot predictions exact")
    save(Path("result.npz"), **fields)
    save(Path("tables.npz"), **fits)
    report(obs, tpi, models, groups)
    if not pilot:
        ci = changes(obs, models, e, n, rows[ix], year)
        ci.to_csv("changes.csv", mode="x", index=False)
        print(
            ci[["control", "metric", "better", "change", "low", "high"]]
            .round(6)
            .to_string(index=False)
        )


if __name__ == "__main__":
    if sys.argv[2] not in ("pilot", "year"):
        raise ValueError("expected pilot or year")
    run(Path(sys.argv[1]), sys.argv[2] == "pilot")
