"""Prepare observed station and terrain-normal sampling points (LV95)."""

import numpy as np
import pandas as pd
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree
from pyproj import Transformer


def stations():
    s = pd.read_csv("slf.csv").set_index("station_code")
    pr = Transformer.from_crs(4326, 2056, always_xy=True)
    s["x"], s["y"] = pr.transform(s.lon, s.lat)
    return s


def prepare():
    s = stations()
    g = np.load("../sek2020/grid.npz")
    z = g["dem"]
    angles = np.deg2rad(np.arange(0, 180, 5))
    dx, dy = np.sin(angles), np.cos(angles)

    def sample(x, y):
        return map_coordinates(z, [(y - 1059125) / 250, (x - 2474125) / 250], order=1)

    parts = []
    for name, q in s.iterrows():
        parts.append([name, 0, q.x, q.y, np.nan, np.nan])
        if q.station_type != "WIND":
            continue
        # Maximise the smaller of the two drops, averaged over the selected radii.
        r = np.array([500, 750, 1000])[:, None]
        a, b = (sample(q.x + sign * r * dx, q.y + sign * r * dy).mean(0) for sign in (-1, 1))
        k = np.argmin(np.maximum(a, b))
        delta = float(q.elevation - max(a[k], b[k]))
        parts[-1][-2:] = [np.rad2deg(angles[k]), delta]
        for d in range(-2000, 2001, 250):
            if d:
                parts.append(
                    [name, d, q.x + d * dx[k], q.y + d * dy[k], np.rad2deg(angles[k]), delta]
                )
    p = pd.DataFrame(parts, columns=["id", "offset", "x", "y", "axis", "relief"])
    for tag, mask, e, n, h in [
        ("H", g["interior"], g["a"], g["b"], g["topo"]),
        ("M", g["swiss"], *np.meshgrid(g["e"], g["n"]), z),
    ]:
        dist, idx = cKDTree(np.c_[e[mask], n[mask]]).query(p[["x", "y"]])
        p[tag] = idx
        p[tag + "dist"] = dist
        p[tag + "z"] = h[mask][idx]
        p[tag + "flat"] = np.flatnonzero(mask)[idx]
    p.to_csv("points.csv", index=False)
    np.savez("locs.npz", **{k: p[k].to_numpy() for k in ["H", "M", "Hflat", "Mflat"]})
    print(len(p), "points")
    a = p[p.offset == 0].set_index("id")
    for name, q in a.dropna(subset=["axis"]).iterrows():
        if not s.active[name]:
            continue
        v = s.loc[
            (np.hypot(s.x - q.x, s.y - q.y) < 2800)
            & (s.elevation < s.elevation[name] - 100)
            & s.active
        ]
        for key, row in v.iterrows():
            angle = np.degrees(np.arctan2(row.x - q.x, row.y - q.y))
            diff = abs((angle - q.axis + 90) % 180 - 90)
            if diff <= 45:
                print(
                    name,
                    key,
                    int(q.axis),
                    int(q.relief),
                    int(diff),
                    round(np.hypot(row.x - q.x, row.y - q.y)),
                    int(s.elevation[name] - row.elevation),
                )


if __name__ == "__main__":
    prepare()
