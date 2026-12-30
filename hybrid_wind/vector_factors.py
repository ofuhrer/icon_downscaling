"""Describe vector errors by measured speed and account for within-hour cancellation."""

from itertools import permutations
from pathlib import Path
import sys

import numpy as np
import pandas as pd


def effects(x, y, u, v, speed, a, b):
    """Change blend to hybrid, averaging marginal effects over the six orders."""
    q = np.hypot(u, v)
    r = np.hypot(a, b)
    if (
        not np.isfinite(q + r + speed).all()
        or np.any(np.minimum(q, r) <= 1.0e-6)
        or np.any(speed <= 0)
        or np.any(r > speed + 2.0e-5)
    ):
        raise ValueError("undefined orientation or inconsistent hourly means")

    def loss(changed):
        length = speed if "speed" in changed else q
        if "cancellation" in changed:
            length = length * (r / speed)
        e, n = (a / r, b / r) if "direction" in changed else (u / q, v / q)
        return np.hypot(length * e - x, length * n - y)

    parts = dict.fromkeys(["speed", "cancellation", "direction"], 0.0)
    for order in permutations(parts):
        prev = loss(())
        for i, term in enumerate(order, 1):
            new = loss(order[:i])
            parts[term] = parts[term] + (new - prev) / 6
            prev = new
    delta = np.hypot(x - a, y - b) - np.hypot(x - u, y - v)
    np.testing.assert_allclose(sum(parts.values()), delta, atol=1.0e-10, rtol=0)
    return parts


def table(p):
    """Use the dated network for point controls and the native grid for paired days."""
    point = "smn" not in p
    j = slice(None) if point else p["smn"]
    s, x, y = np.moveaxis(p["measured"][:, j], -1, 0)
    k = ("u", "v") if point else ("rea_u", "rea_v")
    u, v = (p[name][:, j].astype(float) for name in k)
    q = np.hypot(u, v)
    if (q <= 1.0e-6).any():
        raise ValueError("undefined REA-L direction")
    size = 0.75 * p["dated" if point else "gp"][:, j] + 0.25 * (
        p["station_rea"][:, j] if point else q
    )
    c, d = size * u / q, size * v / q
    cols = dict(
        observed_gap=s - np.hypot(x, y), rea=np.hypot(u - x, v - y), blend=np.hypot(c - x, d - y)
    )
    if not point:
        a, b, speed = (p[name][:, j].astype(float) for name in ("hybrid_u", "hybrid_v", "hybrid"))
        cols.update(
            hybrid=np.hypot(a - x, b - y),
            hybrid_gap=speed - np.hypot(a, b),
            **effects(x, y, c, d, speed, a, b),
        )
        if "hicar_u" in p:
            cols["hicar"] = np.hypot(p["hicar_u"][:, j] - x, p["hicar_v"][:, j] - y)
    rows = []
    for label, keep in [
        ("all", np.isfinite(s)),
        ("<1", s < 1),
        ("1 to <2.5", (s >= 1) & (s < 2.5)),
        ("2.5 to 8", (s >= 2.5) & (s <= 8)),
        (">8", s > 8),
    ]:
        if keep.any():
            row = {k: a[keep].mean() for k, a in cols.items()}
            if not np.isfinite(list(row.values())).all():
                raise ValueError("unpaired vectors")
            rows.append(dict(group=label, n=keep.sum(), **row))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    for path in map(Path, sys.argv[1:]):
        with np.load(path) as p:
            print(path.name)
            print(table(p).round(5).to_string(index=False))
