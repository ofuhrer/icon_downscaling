"""Evaluate the gridded lidar observation operator in HICAR's local coordinate frame."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer


def brackets(axis, q):
    assert np.all(np.diff(axis) > 0)
    k = np.searchsorted(axis, q, side="right").clip(1, len(axis) - 1) - 1
    f = (q - axis[k]) / (axis[k + 1] - axis[k])
    return k, f


def coordinates(g, crs):
    tr = Transformer.from_crs(2056, crs, always_xy=True)
    x, y = tr.transform(g.e.to_numpy(), g.n.to_numpy())
    x0, y0 = tr.transform(g.e0.to_numpy(), g.n0.to_numpy())
    # Use actual 3D sightlines rather than assuming that both LV95 and
    # HICAR grid north coincide, or that a sloping beam is horizontal.
    direction = np.column_stack((x - x0, y - y0, g.z - g.z0))
    length = np.linalg.norm(direction, axis=1)
    assert (length > 100).all()
    return x, y, direction / length[:, None]


def sample(d, time, x, y, h, terrain, direction):
    """Interpolate in horizontal and time coordinates, then bracket height.

    Return both sea-level and equal-clearance variants. Exclude points outside
    the mass-level range, including below the lowest model wind level.
    """
    i, a = brackets(d["axis"], x)
    j, b = brackets(d["axis"], y)
    t, c = brackets(d["time"], time)
    if any((v.min() < 0 or v.max() > 1) for v in (a, b, c)):
        raise ValueError("requests outside sample cube")
    corners = [
        (j, i, (1 - a) * (1 - b)),
        (j, i + 1, a * (1 - b)),
        (j + 1, i, (1 - a) * b),
        (j + 1, i + 1, a * b),
    ]
    surface = sum(d["surface"][jj, ii] * w for jj, ii, w in corners)
    levels = sum(d["z"][:, jj, ii] * w for jj, ii, w in corners)
    assert (np.diff(levels, axis=0) > 0).all()
    q = np.arange(len(h))
    output = {"surface": surface, "lowest": levels[0], "highest": levels[-1]}
    for label, height in [("asl", h), ("agl", h - terrain + surface)]:
        k = np.clip((levels <= height).sum(axis=0) - 1, 0, len(levels) - 2)
        f = (height - levels[k, q]) / (levels[k + 1, q] - levels[k, q])
        valid = (f >= 0) & (f <= 1)
        for mode in ["nearest", "linear"]:
            cc = (c >= 0.5).astype(float) if mode == "nearest" else c
            radial = np.zeros(len(x))
            for component, field in enumerate(("u", "v", "w")):
                v = d[field]
                # Interpolate each component at the target time and height
                # without constructing an array for every time and gate.
                r = sum(
                    w
                    * (
                        (1 - f) * ((1 - cc) * v[t, k, jj, ii] + cc * v[t + 1, k, jj, ii])
                        + f * ((1 - cc) * v[t, k + 1, jj, ii] + cc * v[t + 1, k + 1, jj, ii])
                    )
                    for jj, ii, w in corners
                )
                radial += r * direction[:, component]
            output[label + "_" + mode] = np.where(valid, radial, np.nan)
    return pd.DataFrame(output)


def project(d, gates):
    result = []
    for shift in (0, -1):
        sec = gates.sec + shift * 3600
        selected = sec.between(d["time"][0], d["time"][-1])
        g = gates.loc[selected].copy().reset_index(drop=True)
        if g.empty:
            continue
        x, y, unit = coordinates(g, str(d["crs"]))
        target = sec.loc[selected].to_numpy()
        model = sample(d, target, x, y, g.z.to_numpy(), g.terrain.to_numpy(), unit)
        g["shift"] = shift
        g["utc_sec"] = target
        result.append(pd.concat([g, model], axis=1))
    if not result:
        raise ValueError("No scans coincide with run")
    return pd.concat(result, ignore_index=True)


def stations(d, ml):
    """Approximate ending-hour means by trapezoids over twelve 5 min intervals."""
    assert np.array_equal(ml["ids"], d["station"])
    speed = np.hypot(d["mast_u"], d["mast_v"])
    times = d["time"]
    assert (np.diff(times) == 300).all()
    rows = []
    for t in np.flatnonzero((times % 3600 == 0) & (times >= times[0] + 3600)):
        hour = int(times[t] // 3600)
        if not 0 <= hour < len(ml["t"]):
            continue
        u = speed[t - 12 : t + 1]
        predicted = ((u[0] + u[-1]) * 0.5 + u[1:-1].sum(axis=0)) / 12
        for i, code in enumerate(d["station"]):
            rows.append(
                dict(
                    hour=hour,
                    station=code,
                    mast_m=ml["height"][i],
                    train=ml["train"][i],
                    interior=d["unblended"][i],
                    dz=d["station_z"][i] - d["station_alt"][i],
                    distance=np.hypot(d["sx"][i] - d["sx_cell"][i], d["sy"][i] - d["sy_cell"][i]),
                    obs=ml["obs"][hour, i],
                    hicar=predicted[i],
                    right_endpoint=u[1:, i].mean(),
                    ml_full=ml["full"][hour, i - len(d["station"])],
                    ml_withheld=ml["withheld"][hour, i - len(d["station"])],
                )
            )
    return pd.DataFrame(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("core", type=Path)
    p.add_argument("gates", type=Path)
    p.add_argument("prefix")
    a = p.parse_args()
    d = dict(np.load(a.core))
    obs = pd.read_csv(a.gates)
    out = project(d, obs)
    print(
        out.groupby(["mode", "shift"]).agg(
            {"event": "nunique", "valid": "sum", "asl_linear": "count"}
        )
    )
    out.to_csv(a.prefix + "-rays.csv.gz", index=False)
    m = dict(np.load(f"mlwind-{int(d['dx'])}.npz"))
    assert m["t"][0] == 20448
    stations(d, m).to_csv(a.prefix + "-mast.csv", index=False)
