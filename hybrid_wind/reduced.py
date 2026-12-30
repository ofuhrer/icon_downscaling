"""Ablate thermodynamic profiles and native W on an existing wind replay."""

import argparse
from datetime import datetime, timedelta
from pathlib import Path
import numpy as np
from .solver import Wind
from .analysis import Domain


def reduced(dom, u, v):
    """A fixed reference density and flow tangent to the terrain-following layers."""
    rho = 1.225 * np.exp(-dom.z / 8500.0)
    sy, sx = np.gradient(dom.z, dom.mesh.dx, axis=(1, 2))
    return Wind(u, v, sx * u + sy * v, rho)


def test(folder, prior):
    dom = Domain(folder / "domain.nc")
    base = datetime(2022, 5, 2)
    all_err = {name: [] for name in ["density", "wind_only"]}
    last = None

    def load(h):
        t = base + timedelta(hours=int(h))
        return dom.load(folder / t.strftime("%Y%m%dT%H%M%S.nc"), t)

    for h in np.r_[13:22, 33:42]:
        if last != h - 1:
            left = load(h - 1)
        right = load(h)
        with np.load(prior / f"hour-{h}.npz") as orig:
            assert (
                orig["static_sha256"] == dom.digest and orig["increments"] and orig["end_hour"] == h
            )
            for mode in all_err:
                pair = [reduced(dom, w.u, w.v) for w in (left, right)]
                if mode == "density":
                    pair[0].w = left.w
                    pair[1].w = right.w
                out = dom.hour(*pair, orig["ml"], 0.75, increments=True)
                delta = abs(out["speed"] - orig["speed"])
                vec = np.hypot(out["u"] - orig["u"], out["v"] - orig["v"])
                all_err[mode].append(np.stack([delta, vec]))
        left, last = right, h
    for mode, rows in all_err.items():
        for k, title in enumerate(["speed", "vector"]):
            data = np.asarray(rows)[:, k]
            print(mode, title, "mean p95 p99 max", data.mean(), *np.percentile(data, [95, 99, 100]))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("prior", type=Path)
    test(**vars(p.parse_args()))
