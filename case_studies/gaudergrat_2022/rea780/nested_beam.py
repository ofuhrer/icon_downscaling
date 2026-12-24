"""Sample native ICON winds on the frozen paired lidar catalogue."""
import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy.spatial import Delaunay
from matplotlib.tri import Triangulation

from beam import brackets
from native_flow import unit

LV95 = Transformer.from_crs(4326, 2056, always_xy=True)


def cell_index(d):
    """Piecewise-constant surface diagnostics on the original triangular cells."""
    x, y = LV95.transform(d["vlon"], d["vlat"])
    find = Triangulation(x, y, d["tri"]).get_trifinder()

    def index(e, n):
        result = find(e, n)
        if (result < 0).any():
            raise ValueError("outside ICON surface subset")
        return result

    x, y = LV95.transform(d["lon"], d["lat"])
    np.testing.assert_array_equal(index(x, y), np.arange(len(x)))
    return index


def interpolate(d, g, sec):
    """Barycentric centre interpolation, linear time and staggered vertical levels."""
    core = d["core"]
    x, y = LV95.transform(d["lon"][core], d["lat"][core])
    mesh = Delaunay(np.column_stack((x, y)))
    xy = g[["e", "n"]].to_numpy()
    i = mesh.find_simplex(xy)
    assert i.min() >= 0
    tr = mesh.transform[i]
    b = np.einsum("ijk,ik->ij", tr[:, :2], xy - tr[:, 2])
    weights = np.column_stack((b, 1 - b.sum(axis=1)))
    cells = mesh.simplices[i]
    np.testing.assert_allclose((weights[:, :, None] * mesh.points[cells]).sum(axis=1), xy, atol=1e-6, rtol=0)
    t, c = brackets(d["time"], sec)
    assert c.min() >= 0 and c.max() <= 1
    direction = unit(g)
    half = (d["HHL"][:, cells] * weights).sum(axis=-1)
    assert np.all(np.diff(half, axis=0) > 0)
    full = .5 * (half[1:] + half[:-1])
    z = g.z.to_numpy()
    out = dict(surface=half[0], lowest=full[0], highest=full[-1])
    for label, height in [("asl", z), ("agl", z - g.terrain.to_numpy() + half[0])]:
        valid = (height >= full[0]) & (height <= full[-1])
        for tag, frac in [("linear", c), ("nearest", (c >= .5).astype(float))]:
            if label == "agl" and tag == "nearest":
                continue
            result = np.zeros(len(g))
            for j, key in enumerate(("U", "V", "W")):
                levels = full if j < 2 else half
                k = ((levels <= height).sum(axis=0) - 1).clip(0, len(levels) - 2)
                q = np.arange(len(k))
                f = (height - levels[k, q]) / (levels[k+1, q] - levels[k, q])
                for dt, wt in [(0, 1 - frac), (1, frac)]:
                    for dk, wz in [(0, 1 - f), (1, f)]:
                        v = d[key][(t+dt)[:, None], (k+dk)[:, None], cells]
                        result += direction[:, j] * wt * wz * (weights * v).sum(axis=1)
            out[label + "_" + tag] = np.where(valid, result, np.nan)
    return pd.DataFrame(out)


def rays(d, gates):
    g = pd.concat([gates.assign(shift=h) for h in [0, -1]], ignore_index=True)
    g["utc_sec"] = g.sec + g["shift"] * 3600
    return pd.concat([g, interpolate(d, g, g.utc_sec.to_numpy())], axis=1)
