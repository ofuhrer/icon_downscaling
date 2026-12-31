"""Ablate six-hour persistence in the frozen directional point experiment."""

from pathlib import Path
import sys

import numpy as np

from .conditional import HOUR, blocks
from .corridor import sample_residuals
from .corridor_exposure import controls, descriptors
from .corridor_pass import score
from .corridor_score import setup, transfer


def history(when, fields):
    """Trailing speed and vector coherence, resetting on every missing hour."""
    if when.ndim != 1 or not len(when) or np.isnat(when).any() or np.any(np.diff(when) <= 0 * HOUR):
        raise ValueError("expected ordered wind hours")
    stop = np.arange(len(when)) + 1
    reset = np.where(np.r_[True, np.diff(when) != HOUR], stop - 1, 0)
    start = np.maximum(stop - 6, np.maximum.accumulate(reset))

    def average(x):
        if x.ndim != 2 or len(x) != len(when) or not np.isfinite(x).all():
            raise ValueError("missing weather")
        sums = np.cumsum(np.pad(x, ((1, 0), (0, 0))), axis=0, dtype=float)
        return (sums[stop] - sums[start]) / (stop - start)[:, None]

    result = []
    for level in ("10M_AV", "ml71"):
        u, v = (fields[k + level] for k in ("U_", "V_"))
        if u.shape != v.shape:
            raise ValueError("misaligned wind components")
        length = average(np.hypot(u, v))
        resultant = np.hypot(average(u), average(v))
        result.extend((length, np.minimum(1, resultant / np.maximum(1, length))))
    return np.stack(result, axis=-1).astype("f4")


def fit(features, y, train, name="persistence"):
    from sklearn.ensemble import HistGradientBoostingRegressor

    z, r = sample_residuals(features, y, train)
    return {
        k: HistGradientBoostingRegressor(
            max_leaf_nodes=7,
            max_iter=48,
            learning_rate=0.1,
            min_samples_leaf=500,
            early_stopping=False,
            random_state=2020,
        ).fit(z[:, :n], r)
        for k, n in (("original", 11), (name, 15))
    }


def predict(models, features, ref):
    if not np.isfinite(features).all() or features.shape[-1] != 15:
        raise ValueError("incomplete test features")
    z = features.reshape(-1, 15)
    out = {
        k: np.maximum(0, z[:, 0] + m.predict(z[:, : m.n_features_in_])).reshape(features.shape[:2])
        for k, m in models.items()
    }
    np.testing.assert_array_equal(out["original"], ref)
    return out


def run(h, mode, *, transform=history, name="persistence"):
    import sklearn

    print(sklearn.__version__, mode, flush=True)
    gp, ids, when, x, y, z, geo, weather = setup(h, with_weather=True)
    _, meta = descriptors(h, ids, x, geo)
    extra = transform(when, weather)
    learn = np.concatenate([x, extra[:, : x.shape[1]]], axis=2)
    if mode == "transfer":
        train = (when - HOUR >= np.datetime64("2020-01-08")) & (
            when - HOUR < np.datetime64("2020-12-31T22")
        )
        if train.sum() != 8590:
            raise ValueError("changed training period")
        models = fit(learn, y, train, name)
        for year in (2019, 2023):
            times, test, _, fields = transfer(h, year, ids, geo, gp, with_weather=True)
            mean, obs, ref = controls(h, year, ids, times, meta, False)
            np.testing.assert_array_equal(test[..., 0], mean.astype("f4"))
            features = np.concatenate([test, transform(times, fields)], axis=2)
            out = predict(models, features, ref[..., 0])
            score(year, ids, times, meta, obs, out, False, stem=name)
        return
    if mode not in ("pilot", "development"):
        raise ValueError("unknown split")
    mean, obs, ref = controls(h, 2020, ids, when, meta, False)
    np.testing.assert_array_equal(z[..., 0], mean.astype("f4"))
    features = np.concatenate([z, extra[:, x.shape[1] :]], axis=2)
    out = {k: np.full(obs.shape, np.nan) for k in ("original", name)}
    for q, (train, hold) in enumerate(blocks(when)):
        trial = predict(fit(learn, y, train, name), features[hold], ref[hold, :, 0])
        if mode == "pilot":
            score(2020, ids, when[hold], meta, obs[hold], trial, True, stem=name)
            return
        if q == 0:
            with np.load(f"../pilot/{name}-2020.npz") as p:
                for k, v in dict(ids=ids, ending=when[hold], obs=obs[hold], **trial).items():
                    np.testing.assert_array_equal(p[k], v)
        for k, a in trial.items():
            out[k][hold] = a
    if any(not np.isfinite(a).all() for a in out.values()):
        raise ValueError("incomplete development predictions")
    score(2020, ids, when, meta, obs, out, False, stem=name)


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
