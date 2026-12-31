"""Can a classifier trained in fast REA-L flow identify when to keep more surface wind?"""

from pathlib import Path
import sys

import numpy as np

from .conditional import HOUR, blocks
from .corridor_exposure import controls, descriptors
from .corridor_pass import score
from .corridor_score import setup, transfer
from .corridor_shear import shear
from .season_budget import THRESHOLD

METHODS = ("original", "general", "fast", "two_level")


def sample(x, y, train):
    if x.shape != (*y.shape, 15) or train.shape != (len(y),) or train.dtype != bool:
        raise ValueError("misaligned training fields")
    use = train[:, None] & np.isfinite(x[..., 0]) & (x[..., 1] > 4)
    z = x[use]
    label = y[use]
    if (
        not np.isfinite(z).all()
        or not np.isfinite(label).all()
        or len(np.unique(label > THRESHOLD)) != 2
    ):
        raise ValueError("incomplete training sample")
    return z, label > THRESHOLD


def fit(x, y, train):
    from sklearn.ensemble import HistGradientBoostingClassifier

    z, event = sample(x, y, train)
    print("fast training rows, events", len(z), event.sum(), flush=True)
    return {
        k: HistGradientBoostingClassifier(
            max_leaf_nodes=7,
            max_iter=48,
            learning_rate=0.1,
            min_samples_leaf=500,
            early_stopping=False,
            random_state=2020,
        ).fit(z[:, :n], event)
        for k, n in (("fast", 11), ("two_level", 15))
    }


def release(center, raw, tpi, probability):
    if (
        center.ndim != 2
        or probability.shape != center.shape
        or raw.shape != center.shape
        or tpi.shape != center.shape[1:]
        or not np.isfinite(center + raw + tpi + probability).all()
        or (np.minimum(center, raw) < 0).any()
        or (probability < 0).any()
        or (probability > 1).any()
    ):
        raise ValueError("invalid wind or probability")
    fraction = np.clip(2 * probability - 0.5, 0, 1)
    weight = fraction * np.clip(-tpi / 50, 0, 1) * np.clip((raw - 4) / 4, 0, 1)
    return center + weight * np.maximum(0, raw - center)


def predict(models, x, ref, tpi):
    center, general = np.moveaxis(ref, -1, 0)
    raw = x[..., 1]
    if x.shape != (*center.shape, 15) or not np.isfinite(x).all():
        raise ValueError("missing predictors")
    np.testing.assert_array_equal(x[..., 2], np.broadcast_to(tpi, raw.shape))
    out = dict(original=center, general=release(center, raw, tpi, general))
    use = (raw > 4) & (raw > center) & (tpi < 0)
    for method, model in models.items():
        prob = np.zeros_like(center)
        if use.any():
            prob[use] = model.predict_proba(x[use][:, : model.n_features_in_])[:, 1]
        out[method] = release(center, raw, tpi, prob)
    return out


def evaluate(year, ids, when, meta, obs, out, pilot):
    score(year, ids, when, meta, obs, out, pilot, stem="release")
    other = (meta["tpi"] < -50) & ~np.isin(ids, ["VSMAD", "SLFFLU"])
    from .dense_score import speed_metrics

    for k, v in out.items():
        values = speed_metrics(obs[:, other], v[:, other])
        print("other", k, values["hits"], values["false"], round(values["mae"], 5))


def run(h, mode):
    gp, ids, when, x, y, z, geo, weather = setup(h, with_weather=True)
    _, meta = descriptors(h, ids, x, geo)
    extra = shear(when, weather)
    train_x = np.concatenate([x, extra[:, : x.shape[1]]], axis=-1)
    if mode == "transfer":
        train = (when - HOUR >= np.datetime64("2020-01-08")) & (
            when - HOUR < np.datetime64("2020-12-31T22")
        )
        if train.sum() != 8590:
            raise ValueError("unexpected training window")
        models = fit(train_x, y, train)
        for year in (2019, 2023):
            times, test, _, fields = transfer(h, year, ids, geo, gp, with_weather=True)
            mean, obs, ref = controls(h, year, ids, times, meta, False)
            np.testing.assert_array_equal(test[..., 0], mean.astype("f4"))
            features = np.concatenate([test, shear(times, fields)], axis=-1)
            out = predict(models, features, ref, meta["tpi"])
            evaluate(year, ids, times, meta, obs, out, False)
        return
    if mode not in ("pilot", "development"):
        raise ValueError("unknown mode")
    mean, obs, ref = controls(h, 2020, ids, when, meta, False)
    np.testing.assert_array_equal(z[..., 0], mean.astype("f4"))
    test = np.concatenate([z, extra[:, x.shape[1] :]], axis=-1)
    out = {k: np.full(obs.shape, np.nan, dtype=float) for k in METHODS}
    for q, (train, hold) in enumerate(blocks(when)):
        trial = predict(fit(train_x, y, train), test[hold], ref[hold], meta["tpi"])
        if mode == "pilot":
            evaluate(2020, ids, when[hold], meta, obs[hold], trial, True)
            return
        if q == 0:
            with np.load("../pilot/release-2020.npz") as a:
                for k, v in dict(ids=ids, ending=when[hold], obs=obs[hold], **trial).items():
                    np.testing.assert_array_equal(a[k], v)
        for k, v in trial.items():
            out[k][hold] = v
    if any(not np.isfinite(v).all() for v in out.values()):
        raise ValueError("incomplete development prediction")
    np.testing.assert_array_equal(out["original"], ref[..., 0])
    evaluate(2020, ids, when, meta, obs, out, False)


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
