"""Test a local wind axis and speed scale derived only from training-period REA-L."""

from pathlib import Path
import sys

import numpy as np

from .conditional import HOUR, blocks
from .corridor import sample_residuals
from .corridor_exposure import controls, descriptors
from .corridor_pass import score
from .corridor_score import setup, transfer

WIDTH = {"original": 11, "scale": 14, "axis": 17}


def reference(weather, train):
    """Surface second angular moment, weighted by kinetic energy, and RMS scales."""
    if train.ndim != 1 or train.dtype != bool or not train.any():
        raise ValueError("empty or invalid training mask")
    u, v, a, b = (
        weather[k][train].astype(float) for k in ("U_10M_AV", "V_10M_AV", "U_ml71", "V_ml71")
    )
    if u.ndim != 2 or not (u.shape == v.shape == a.shape == b.shape):
        raise ValueError("misaligned wind components")
    energy = (u * u + v * v).mean(0)
    upper = (a * a + b * b).mean(0)
    if not np.isfinite(energy + upper).all() or np.any(np.minimum(energy, upper) <= 0):
        raise ValueError("missing or persistently calm reference")
    return np.column_stack(
        [
            np.sqrt(energy),
            np.sqrt(upper),
            (u * u - v * v).mean(0) / energy,
            (2 * u * v).mean(0) / energy,
        ]
    )


def augment(x, weather, ref):
    if x.ndim != 3 or x.shape[-1] != 11 or ref.shape != (x.shape[1], 4):
        raise ValueError("misaligned wind reference")
    np.testing.assert_array_equal(x[..., 1], weather["WSPEED_10M_AV"].astype("f4"))
    rms, upper, c, s = ref.T

    # Dot doubled angles to identify both directions on the same axis.
    # Weight by anisotropy and damp calm hours below 1 m/s.
    def alignment(level):
        u, v = (weather[k + level].astype(float) for k in ("U_", "V_"))
        if u.shape != x.shape[:2] or v.shape != u.shape:
            raise ValueError("misaligned hourly wind")
        return (c * (u * u - v * v) + s * 2 * u * v) / np.maximum(1, u * u + v * v)

    z = np.empty((*x.shape[:2], WIDTH["axis"]), dtype="f4")
    z[..., :11] = x
    z[..., 11] = rms
    z[..., 12] = rms / upper
    z[..., 13] = x[..., 1] / rms
    z[..., 14] = np.hypot(c, s)
    z[..., 15] = alignment("10M_AV")
    z[..., 16] = alignment("ml71")
    if not np.isfinite(z[..., 11:]).all():
        raise ValueError("missing wind feature")
    return z


def subset(weather, rows, cols):
    return {k: v[rows, cols] for k, v in weather.items()}


def fit(x, y, weather, train):
    from sklearn.ensemble import HistGradientBoostingRegressor

    n = x.shape[1]
    ref = reference(weather, train)
    z, residual = sample_residuals(
        augment(x, subset(weather, slice(None), slice(n)), ref[:n]), y, train
    )
    models = {
        name: HistGradientBoostingRegressor(
            max_leaf_nodes=7,
            max_iter=48,
            learning_rate=0.1,
            min_samples_leaf=500,
            early_stopping=False,
            random_state=2020,
        ).fit(z[:, :width], residual)
        for name, width in WIDTH.items()
    }
    return models, ref[n:]


def apply_models(x, weather, models, ref):
    z = augment(x, weather, ref).reshape(-1, WIDTH["axis"])
    if not np.isfinite(z).all():
        raise ValueError("incomplete held-out features")
    return {
        name: np.maximum(0, z[:, 0] + models[name].predict(z[:, :width])).reshape(x.shape[:2])
        for name, width in WIDTH.items()
    }


def predict(x, weather, models, ref, control):
    out = apply_models(x, weather, models, ref)
    np.testing.assert_array_equal(out["original"], control)
    return out


def run(h, mode):
    import sklearn

    print(sklearn.__version__, mode, flush=True)
    gp, ids, when, x, y, z, geo, weather = setup(h, with_weather=True)
    _, meta = descriptors(h, ids, x, geo)
    if mode == "transfer":
        train = (when - HOUR >= np.datetime64("2020-01-08")) & (
            when - HOUR < np.datetime64("2020-12-31T22")
        )
        if train.sum() != 8590:
            raise ValueError("unexpected transfer dates")
        models, ref = fit(x, y, weather, train)
        for year in (2019, 2023):
            times, test, _, fields = transfer(h, year, ids, geo, gp, with_weather=True)
            mean, obs, control = controls(h, year, ids, times, meta, False)
            np.testing.assert_array_equal(test[..., 0], mean.astype("f4"))
            out = predict(test, fields, models, ref, control[..., 0])
            score(year, ids, times, meta, obs, out, False, stem="axis")
        return
    if mode not in ("pilot", "development"):
        raise ValueError("expected pilot, development or transfer")
    mean, obs, control = controls(h, 2020, ids, when, meta, False)
    np.testing.assert_array_equal(z[..., 0], mean.astype("f4"))
    out = {k: np.full(obs.shape, np.nan) for k in WIDTH}
    for q, (train, hold) in enumerate(blocks(when)):
        models, ref = fit(x, y, weather, train)
        fields = subset(weather, hold, slice(x.shape[1], None))
        pred = predict(z[hold], fields, models, ref, control[hold, :, 0])
        if mode == "pilot":
            score(2020, ids, when[hold], meta, obs[hold], pred, True, stem="axis")
            return
        if q == 0:
            with np.load("../pilot/axis-2020.npz") as p:
                for k, v in dict(ending=when[hold], ids=ids, obs=obs[hold], **pred).items():
                    np.testing.assert_array_equal(p[k], v)
        for k in pred:
            out[k][hold] = pred[k]
    if any(not np.isfinite(v).all() for v in out.values()):
        raise ValueError("incomplete development coverage")
    score(2020, ids, when, meta, obs, out, False, stem="axis")


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
