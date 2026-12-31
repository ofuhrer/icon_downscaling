"""Test simultaneous two-level wind speed contrast and turning on the frozen point split."""

from pathlib import Path
import sys

import numpy as np

from .corridor_persistence import run


def shear(when, fields):
    """Vector difference, signed relative speed and two components of directional alignment."""
    u, v, a, b = [fields[k].astype(float) for k in ("U_10M_AV", "V_10M_AV", "U_ml71", "V_ml71")]
    if (
        u.ndim != 2
        or not (u.shape == v.shape == a.shape == b.shape)
        or when.shape != (len(u),)
        or not np.isfinite(u + v + a + b).all()
    ):
        raise ValueError("missing or misaligned wind levels")
    lower, upper = np.hypot(u, v), np.hypot(a, b)
    scale = np.maximum(1, lower) * np.maximum(1, upper)
    return np.stack(
        [
            np.hypot(u - a, v - b),
            (lower - upper) / np.maximum(1, lower + upper),
            (u * a + v * b) / scale,
            (u * b - v * a) / scale,
        ],
        axis=-1,
        dtype="f4",
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2], transform=shear, name="shear")
