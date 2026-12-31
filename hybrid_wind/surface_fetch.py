"""Compare local and upwind surface fractions under identical terrain and station inputs."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from .boundary import GRID
from .conditional import HOUR, blocks
from .corridor import sample_residuals
from .corridor_exposure import controls, descriptors
from .corridor_pass import score
from .corridor_score import setup, transfer
from .daily import sealed
from .produce import digest
from .replay import save

KEYS = ("tall", "water", "ice", "bare")
DIRECTIONS = 16
COVER = "ae7048ba144b3d04dc9c86f9cfd5b21ddc04fe52c48703cfc2d1e2c6488f8c78"
ARMS = dict(original=slice(11), local=slice(15), ring=slice(19), upwind=np.r_[:15, 19:23])


def weights(offset):
    """One local disc, one annulus and 16 smoothly weighted wedges on the annulus."""
    if offset.ndim != 2 or offset.shape[1] != 2 or not np.isfinite(offset).all():
        raise ValueError("invalid cell geometry")
    r = np.hypot(*offset.T)
    a = np.arange(DIRECTIONS) * (2 * np.pi / DIRECTIONS)
    cosine = (np.stack([np.cos(a), np.sin(a)], axis=1) @ offset.T) / np.maximum(r, 1)
    near = r <= 500
    outer = (r > 500) & (r <= 2000)
    w = np.vstack([near, outer, outer * np.maximum(0, cosine) ** 4])
    if np.any(w.sum(1) < 1):
        raise ValueError("missing cover support")
    return w / w.sum(1, keepdims=True)


def sample_cover(coords, surface, points):
    if (
        surface.shape != (len(coords), 4)
        or points.ndim != 2
        or points.shape[1] != 2
        or not np.isfinite(surface).all()
        or np.any(surface < 0)
        or np.any(surface.sum(1) > 1.00001)
    ):
        raise ValueError("invalid surface fractions")
    tree = cKDTree(coords)
    out = []
    for p, ix in zip(points, tree.query_ball_point(points, 2000), strict=True):
        # Each complete 2 km disc contains about 314 cells at 200 m.
        if not 290 <= len(ix) <= 340:
            raise ValueError(f"incomplete 2 km surface at {p} with {len(ix)} cells")
        out.append(weights(coords[ix] - p) @ surface[ix])
    return np.asarray(out, dtype="f4")


def upwind(table, u, v):
    """Interpolate towards the source direction. Blend back to isotropic when calm."""
    if (
        u.shape != v.shape
        or u.ndim != 2
        or table.shape != (u.shape[1], 2 + DIRECTIONS, len(KEYS))
        or not np.isfinite(u + v).all()
        or not np.isfinite(table).all()
    ):
        raise ValueError("misaligned wind or exposure")
    a = np.arctan2(-v.astype(float), -u.astype(float)) * (DIRECTIONS / (2 * np.pi))
    left = np.floor(a).astype(int)
    col = np.arange(u.shape[1])
    base = table[col, 2 + left % DIRECTIONS]
    adj = table[col, 2 + (left + 1) % DIRECTIONS]
    directional = base + (adj - base) * (a - left)[..., None]
    mean = table[:, 1]
    return (mean + np.minimum(np.hypot(u, v), 1)[..., None] * (directional - mean)).astype("f4")


def prepare(h, ids, x, geo):
    learn, meta = descriptors(h, ids, x, geo)
    source = sealed(h / "land-cover-6037046", "cover")
    if digest(source) != COVER:
        raise ValueError("changed 200 m land cover")
    with (
        np.load(h / "quality-747e56d/plan-2020.npz") as plan,
        np.load(h / "extra-689e7db/extra.npz") as extra,
        np.load(h.parent / "sek2020/annual-context.npz") as annual,
        np.load(h.parent / "sek2020/grid.npz") as grid,
        np.load(source) as f,
    ):
        order = np.r_[plan["context"], extra["ids"], ids]
        ix = pd.Index(np.r_[annual["context"], annual["ids"]]).get_indexer(order)
        if min(ix) < 0 or len(order) != x.shape[1] + len(ids) or f["grid"] != GRID:
            raise ValueError("inconsistent station or grid identity")
        np.testing.assert_array_equal(
            annual["TOPO_TPI_2000M"][0, ix], np.r_[learn["tpi"], meta["tpi"]]
        )
        points = np.column_stack(
            [annual["TOPO_" + name][0, ix] for name in ("EASTING", "NORTHING")]
        )
        coords = np.column_stack([grid[k].ravel() for k in ("a", "b")])
        surface = np.column_stack([f[k].ravel() for k in KEYS])
        table = sample_cover(coords, surface, points)
        print("source and epoch", f["source"], f["epoch"], flush=True)
    save(Path("exposure.npz"), ids=order, points=points, cover=COVER, table=table)
    return meta, table


def augment(x, weather, table):
    u, v = (weather[k + "_10M_AV"] for k in ("U", "V"))
    np.testing.assert_array_equal(x[..., 1], weather["WSPEED_10M_AV"].astype("f4"))
    local = np.broadcast_to(table[:, 0], (*x.shape[:2], 4))
    ring = np.broadcast_to(table[:, 1], local.shape)
    return np.concatenate([x, local, ring, upwind(table, u, v)], axis=2)


def fit(features, y, train):
    from sklearn.ensemble import HistGradientBoostingRegressor

    z, residual = sample_residuals(features, y, train)
    print("sampled", len(z), flush=True)
    return {
        name: HistGradientBoostingRegressor(
            max_leaf_nodes=7,
            max_iter=48,
            learning_rate=0.1,
            min_samples_leaf=500,
            early_stopping=False,
            random_state=2020,
        ).fit(z[:, ix], residual)
        for name, ix in ARMS.items()
    }


def predict(models, features, ref):
    if not np.isfinite(features).all() or features.shape[-1] != 23:
        raise ValueError("invalid exposure predictors")
    z = features.reshape(-1, 23)
    trial = {
        name: np.maximum(0, z[:, 0] + model.predict(z[:, ARMS[name]])).reshape(ref.shape)
        for name, model in models.items()
    }
    np.testing.assert_array_equal(trial["original"], ref)
    return trial


def run(h, mode):
    import sklearn

    print(sklearn.__version__, mode, flush=True)
    gp, ids, when, x, y, z, geo, weather = setup(h, with_weather=True)
    meta, table = prepare(h, ids, x, geo)
    n = x.shape[1]
    learn = augment(x, {k: v[:, :n] for k, v in weather.items()}, table[:n])
    if mode == "transfer":
        train = (when - HOUR >= np.datetime64("2020-01-08")) & (
            when - HOUR < np.datetime64("2020-12-31T22")
        )
        if train.sum() != 8590:
            raise ValueError("changed transfer calendar")
        models = fit(learn, y, train)
        for year in (2019, 2023):
            times, test, _, fields = transfer(h, year, ids, geo, gp, with_weather=True)
            mean, obs, ref = controls(h, year, ids, times, meta, False)
            np.testing.assert_array_equal(test[..., 0], mean.astype("f4"))
            trial = predict(models, augment(test, fields, table[n:]), ref[..., 0])
            score(year, ids, times, meta, obs, trial, False, stem="fetch")
        return
    if mode not in ("pilot", "development"):
        raise ValueError("unknown split")
    mean, obs, ref = controls(h, 2020, ids, when, meta, False)
    np.testing.assert_array_equal(z[..., 0], mean.astype("f4"))
    features = augment(z, {k: v[:, n:] for k, v in weather.items()}, table[n:])
    out = {k: np.full(obs.shape, np.nan) for k in ARMS}
    for q, (train, hold) in enumerate(blocks(when)):
        trial = predict(fit(learn, y, train), features[hold], ref[hold, :, 0])
        if mode == "pilot":
            score(2020, ids, when[hold], meta, obs[hold], trial, True, stem="fetch")
            return
        if q == 0:
            with np.load("../pilot/fetch-2020.npz") as p:
                for k, v in dict(ids=ids, ending=when[hold], obs=obs[hold], **trial).items():
                    np.testing.assert_array_equal(p[k], v)
        for k, a in trial.items():
            out[k][hold] = a
    if any(not np.isfinite(a).all() for a in out.values()):
        raise ValueError("missing development predictions")
    score(2020, ids, when, meta, obs, out, False, stem="fetch")


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
