"""Station-only test of flow relative to the surrounding 250 m terrain."""

import numpy as np
from scipy.ndimage import map_coordinates

SECTORS = 32
VARIANTS = ("scalar", "aloft", "directional")


def horizon(dem, x, y):
    """Maximum signed slope on 32 outward rays. Coordinates are fractional DEM indices."""
    if dem.ndim != 2 or x.ndim != 1 or x.shape != y.shape or not len(x):
        raise ValueError("expected one DEM and paired coordinates")
    angle = np.arange(SECTORS)[:, None, None] * (2 * np.pi / SECTORS)
    steps = np.arange(1, 13)[None, :, None]

    def sample(i, j):
        return map_coordinates(dem.astype(float, copy=False), [j, i], order=1, cval=np.nan)

    center = sample(x, y)
    rays = sample(x + steps * np.cos(angle), y + steps * np.sin(angle))
    if not np.isfinite(rays).all() or not np.isfinite(center).all():
        raise ValueError("missing terrain along horizon")
    return np.arctan(((rays - center) / (250 * steps)).max(axis=1))


def relative(table, u, v):
    """Interpolate terrain angles relative to the flow vector in the horizontal plane."""
    if u.ndim != 2 or u.shape != v.shape or table.shape != (SECTORS, u.shape[1]):
        raise ValueError("mismatched terrain and velocity")
    if not np.isfinite(u + v).all() or not np.isfinite(table).all():
        raise ValueError("invalid terrain or velocity")
    a = np.arctan2(v.astype(float), u) * (SECTORS / (2 * np.pi))
    left = np.floor(a).astype(int)
    f = a - left
    cols = np.arange(u.shape[1])

    def view(offset):
        k = (left + offset) % SECTORS
        return (1 - f) * table[k, cols] + f * table[(k + 1) % SECTORS, cols]

    down, up = view(0), view(SECTORS // 2)
    sides = (view(SECTORS // 4) + view(-SECTORS // 4)) / 2
    # Null directional contrast at calm speeds, smoothly damp below 1 m/s.
    weight = np.minimum(np.hypot(u, v), 1)
    return weight * (sides - (up + down) / 2), weight * (up - down)


def features(speed, fields, tpi, small, elevation, rays):
    raw = fields["WSPEED_10M_AV"]
    aloft = fields["WSPEED_ml71"]
    if speed.shape != raw.shape or raw.shape != aloft.shape or speed.ndim != 2:
        raise ValueError("misaligned winds")
    if any(v.shape != (speed.shape[1],) for v in [tpi, small, elevation]):
        raise ValueError("misaligned terrain")
    parts = [speed, raw, tpi, small, elevation, aloft]
    for level in ("10M_AV", "ml71"):
        parts.extend(relative(rays, fields["U_" + level], fields["V_" + level]))
    parts.append(fields["SX_500M_10M"])
    return np.stack([np.broadcast_to(v, speed.shape) for v in parts], axis=-1, dtype="f4")


def predictors(x, variant):
    end = {"scalar": 5, "aloft": 6, "directional": 11}[variant]
    if x.shape[-1] != 11:
        raise ValueError("incomplete predictors")
    return x[..., :end]


def sample_residuals(x, y, train):
    if x.shape[:2] != y.shape or train.shape != (len(y),) or train.dtype != bool:
        raise ValueError("misaligned training sample")
    valid = np.isfinite(x[..., 0]) & train[:, None]
    if not np.isfinite(y[valid]).all() or not valid.any():
        raise ValueError("missing training responses")
    # Identical outcome-independent draws in all three models.
    ids = np.flatnonzero(valid)
    i, j = np.unravel_index(
        np.random.default_rng(2020).choice(ids, min(len(ids), 400000), replace=False), valid.shape
    )
    z = x[i, j]
    if not np.isfinite(z).all():
        raise ValueError("invalid predictors")
    residual = y[i, j].astype(float) - z[:, 0]
    print("eligible and sampled", len(ids), len(z), flush=True)
    return z, residual


def fit(x, y, train):
    from sklearn.ensemble import HistGradientBoostingRegressor

    z, residual = sample_residuals(x, y, train)
    return {
        k: HistGradientBoostingRegressor(
            max_leaf_nodes=7,
            max_iter=48,
            learning_rate=0.1,
            min_samples_leaf=500,
            early_stopping=False,
            random_state=2020,
        ).fit(predictors(z, k), residual)
        for k in VARIANTS
    }


def predict(models, x):
    if not np.isfinite(x).all():
        raise ValueError("invalid held-out weather")
    return {
        k: np.maximum(
            0, x[..., 0] + m.predict(predictors(x.reshape(-1, x.shape[-1]), k)).reshape(x.shape[:2])
        )
        for k, m in models.items()
    }
