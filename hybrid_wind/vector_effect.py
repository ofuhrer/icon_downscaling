"""Separate changes in vector magnitude and orientation on paired station-hours."""

from pathlib import Path
import sys

import numpy as np
from .score_pair import spatial_difference


def decompose(x, y, u, v, a, b):
    """Average both orders for replacing a control vector by a hybrid vector."""
    s = np.hypot(u, v)
    t = np.hypot(a, b)
    if not ((s > 1.0e-6) & (t > 1.0e-6)).all():
        raise ValueError("undefined orientation")

    def loss(p, q):
        return np.hypot(x - p, y - q)

    control = loss(u, v)
    hybrid = loss(a, b)
    size_first = loss(t * u / s, t * v / s)
    turn_first = loss(s * a / t, s * b / t)
    magnitude = ((size_first - control) + (hybrid - turn_first)) / 2
    orientation = ((turn_first - control) + (hybrid - size_first)) / 2
    np.testing.assert_allclose(magnitude + orientation, hybrid - control, rtol=0, atol=1.0e-10)
    return magnitude, orientation


def check(path):
    with np.load(path / "paired.npz" if path.is_dir() else path) as p:
        s = p["smn"]
        x, y = p["measured"][:, s, 1], p["measured"][:, s, 2]
        u, v = p["rea_u"][:, s].astype(float), p["rea_v"][:, s].astype(float)
        a, b = p["hybrid_u"][:, s], p["hybrid_v"][:, s]
        f = 0.25 + 0.75 * p["gp"][:, s] / np.hypot(u, v)
        if not np.isfinite(f).all():
            raise ValueError("invalid direction")
        mag, turn = decompose(x, y, u * f, v * f, a, b)
        parts = dict(net=mag + turn, magnitude=mag, direction=turn)
        if "hicar_u" in p:
            parts["vs_hicar"] = np.hypot(x - a, y - b) - np.hypot(
                x - p["hicar_u"][:, s], y - p["hicar_v"][:, s]
            )
        for name, delta in parts.items():
            vsite = np.nanmean(delta, axis=0)
            if not np.isfinite(vsite).all():
                raise ValueError("missing site")
            print(
                p["ending_utc"][0],
                name,
                "pooled",
                np.nanmean(delta),
                "equal-site",
                spatial_difference(
                    p["e"][s],
                    p["n"][s],
                    np.zeros_like(vsite),
                    np.maximum(vsite, 0),
                    np.maximum(-vsite, 0),
                ),
            )


if __name__ == "__main__":
    for k in sys.argv[1:]:
        check(Path(k))
