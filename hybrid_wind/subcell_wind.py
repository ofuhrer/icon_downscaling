"""Spatial sampling of a projected hourly mean at the 25 native terrain points."""

import numpy as np


def distribute(wind, targets):
    """Preserve each cell's speed and vector means. The regularizer damps calm contrasts."""
    if wind.shape[-1:] != (3,) or targets.shape != (*wind.shape[:-1], 25):
        raise ValueError("expected speed, u, v and 25 colocated targets")
    if (
        not np.isfinite(targets).all()
        or not np.isfinite(wind).all()
        or (targets < 0).any()
        or np.any(np.hypot(wind[..., 1], wind[..., 2]) > wind[..., 0] + 2e-5)
        or (wind[..., 0] < 0).any()
    ):
        raise ValueError("invalid wind or subcell target")
    w = targets.astype(float) + 0.5
    w /= w.mean(-1, keepdims=True)
    return wind[..., None, :] * w[..., None]


def nearest(patch):
    """Find the closest 50 m support inside the actual 250 m verification cell."""
    ij = []
    for coord, name in (("x", "e"), ("y", "n")):
        axis = patch[coord][:, 3:8]
        x = patch[name]
        if (
            not np.all(np.diff(axis, axis=1) == 50)
            or x.shape != axis[:, 2].shape
            or not np.isfinite(x).all()
            or np.any(abs(axis[:, 2] - x) > 125)
        ):
            raise ValueError("invalid terrain support")
        ij.append(np.minimum(4, np.floor((x - axis[:, 0]) / 50 + 0.5).astype(int)))
    i, j = ij
    return 5 * j + i
