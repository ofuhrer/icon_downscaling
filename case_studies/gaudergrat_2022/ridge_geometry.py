"""Compare the model terrain and beam coverage before inspecting verification scores."""

from pathlib import Path
import argparse

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image
from pyproj import Transformer
from scipy.interpolate import RegularGridInterpolator

from gates import BINS


def sample(core, east, north, name):
    x, y = Transformer.from_crs(2056, str(core["crs"]), always_xy=True).transform(east, north)
    xy = (core["axis"], core["axis"])
    return RegularGridInterpolator(xy, core[name])((y, x))


def coverage(core, gates):
    q = gates.copy()
    q["model"] = sample(core, q.e.to_numpy(), q.n.to_numpy(), "surface")
    q["dz"] = q.model - q.terrain
    q["lowest"] = sample(core, q.e.to_numpy(), q.n.to_numpy(), "lowest")
    q["highest"] = sample(core, q.e.to_numpy(), q.n.to_numpy(), "highest")
    q["covered"] = q.z.between(q.lowest, q.highest)
    q["clearance"] = (q.z + q.dz).between(q.lowest, q.highest)
    rows = []
    for (mode, sign), g in q.groupby(["mode", np.sign(q.ref)]):
        for mid in BINS:
            sel = (g.offset * sign - mid).abs() < 45
            if mode == "RHI":
                sel = (g.offset * sign - mid).abs().le(60) & (g.z - 2370).abs().le(30)
            b = g[sel]
            if b.empty:
                continue
            rows.append(
                dict(
                    dx=int(core["dx"]),
                    mode=mode,
                    flow="SE" if sign < 0 else "NW",
                    offset=mid,
                    scans=b.event.nunique(),
                    valid=len(b),
                    matched=b.covered.sum(),
                    shared=(b.covered & b.clearance).sum(),
                    dz_median=b.dz.median(),
                    dz_q10=b.dz.quantile(0.1),
                    dz_q90=b.dz.quantile(0.9),
                    bare_clearance=(b.z - b.terrain).median(),
                    model_clearance=(b.z - b.model).median(),
                )
            )
    return rows


def run(a):
    e = pd.read_csv(a.episodes)
    q = pd.read_csv(a.gates)
    q = q[q.valid & q.event.isin(e.rhe_clock)]
    assert q.event.nunique() == len(e)
    s = np.arange(-500, 501, 2)
    x, y = 2779824 - s * np.sqrt(0.75), 1192219 + s * 0.5
    im = np.asarray(Image.open(a.dem))
    assert im.shape == (1500, 1500)
    z = im[((1194000 - y) // 2).astype(int), ((x - 2778000) // 2).astype(int)]
    profiles = {"distance_NW": s, "swissALTI3D": z}
    rows = []
    for p in a.cores:
        with np.load(p) as d:
            core = {name: d[name] for name in ("dx", "crs", "axis", "surface")}
            assert int(d["extent"]) == 32 and d["time"][-1] >= 7200
            levels = d["z"]
            core.update(lowest=levels[0], highest=levels[-1])
        dx = int(core["dx"])
        if dx in profiles:
            raise ValueError("One core per resolution")
        profiles[dx] = sample(core, x, y, "surface")
        rows.extend(coverage(core, q))
    a.out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(a.out / "coverage.csv", index=False, float_format="%.4f")
    pd.DataFrame(profiles).to_csv(a.out / "terrain.csv", index=False, float_format="%.3f")
    draw(profiles, a.out / "terrain.png")


def draw(p, dest):
    colors = {250: "#744394", 200: "#d05a20", 100: "#037b81", 50: "#3158b4"}
    ink = "#122d3a"
    s = p["distance_NW"]
    fig, ax = plt.subplots(figsize=(10.3, 5.5))
    fig.subplots_adjust(left=0.10, bottom=0.25, right=0.95, top=0.77)
    fig.text(
        0.094,
        0.91,
        "Which part of the ridge does the beam sample?",
        fontsize=18,
        color=ink,
        weight="bold",
    )
    fig.text(
        0.094,
        0.845,
        "Gaudergrat   /   Central transect through the DEM crest   ·   Model terrain at the lidar coordinates",
        fontsize=10.5,
        color=ink,
    )
    ax.axhline(2306, color="#9d3235", lw=1.6, ls="--")
    ax.text(-490, 2312, "Horizontal lidar beam   /   2,306 m", fontsize=10, color="#9d3235")
    ax.axvline(0, color="#a4b9b8", lw=1)
    ax.fill_between(s, p["swissALTI3D"], 0, color="#eef2f1")
    ax.plot(s, p["swissALTI3D"], label="2 m bare earth", lw=2.3, color=ink)
    for dx, c in colors.items():
        if dx in p:
            ax.plot(s, p[dx], lw=1.8, color=c, label=f"{dx} m HICAR")
    ax.set(
        xlim=(-500, 500),
        ylim=(min(a.min() for name, a in p.items() if name != "distance_NW") - 8, 2332),
        ylabel="Elevation (m ASL)",
        xlabel="Distance from crest (m)     ·     SE at left, NW at right",
    )
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.20)
    fig.legend(
        *ax.get_legend_handles_labels(),
        loc="lower center",
        ncol=5,
        frameon=False,
        bbox_to_anchor=(0.51, 0.07),
    )
    fig.text(
        0.094,
        0.035,
        "Bare earth from swisstopo swissALTI3D. Model terrain from Copernicus GLO-30, interpolated to the transect. Snow depth excluded.",
        fontsize=8.5,
        color=ink,
    )
    fig.savefig(dest, dpi=165)
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ["episodes", "gates", "dem", "out"]:
        p.add_argument(name, type=Path)
    p.add_argument("cores", nargs="+", type=Path)
    run(p.parse_args())
