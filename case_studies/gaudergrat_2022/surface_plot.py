"""Matched hourly scalar maps with actual grid edges and common colour scale."""

import argparse
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
from pyproj import Transformer


def run(core, ml, output):
    d = dict(np.load(core))
    m = dict(np.load(ml))
    dx = int(d["dx"])
    n = 4000 // dx
    assert np.allclose(np.diff(m["x"][:n]), dx)
    axis = d["axis8"]
    edges = np.r_[axis - dx / 2, axis[-1] + dx / 2]
    tr = Transformer.from_crs(str(d["crs"]), 2056, always_xy=True)
    e, north = tr.transform(*np.meshgrid(edges, edges))
    em, nm = np.meshgrid(np.linspace(2778000, 2782000, n + 1), np.linspace(1190000, 1194000, n + 1))
    speed = np.hypot(d["u10"], d["v10"])
    ink = "#162f39"
    fig, axes = plt.subplots(2, 3, figsize=(11, 8.65))
    fig.subplots_adjust(left=0.088, right=0.914, top=0.835, bottom=0.1, wspace=0.065, hspace=0.095)
    fig.text(
        0.087,
        0.937,
        "Gaudergrat   /   hourly wind speed at 10 m",
        fontsize=20,
        weight="bold",
        color=ink,
    )
    fig.text(
        0.087,
        0.891,
        f"2 May 2022   ·   {dx} m grids   ·   Fixed 4 km square   ·   All fields share the same colour scale",
        color=ink,
        fontsize=11,
    )
    for col, title in enumerate(
        [f"HICAR  /  {int(d['extent'])} km", "MLWind  /  withheld", "MLWind  /  full network"]
    ):
        axes[0, col].set_title(title, loc="left", weight="bold", color=ink, fontsize=11)
    for row, hour in enumerate([15, 17]):
        t = np.flatnonzero(d["time"] == hour * 3600).item()
        assert t >= 12 and m["t"][hour] == 20448 + hour
        h = ((speed[t - 12] + speed[t]) * 0.5 + speed[t - 11 : t].sum(axis=0)) / 12
        line = np.arange(-400, 401, 10)
        for col, (x, y, z) in enumerate(
            [
                (e, north, h),
                (em, nm, m["withheld"][hour, : n * n].reshape(n, n)),
                (em, nm, m["full"][hour, : n * n].reshape(n, n)),
            ]
        ):
            ax = axes[row, col]
            mesh = ax.pcolormesh(x, y, z, shading="flat", cmap="viridis", vmin=0, vmax=5)
            ax.plot(2779824 - line * np.sqrt(0.75), 1192219 + line * 0.5, color="white", lw=1.2)
            ax.scatter(2779824, 1192219, marker="^", s=42, color="white", edgecolor=ink, zorder=3)
            ax.scatter(2780431, 1191680, s=33, marker="s", color="white", edgecolor=ink, zorder=3)
            ax.set(
                xlim=(2778000, 2782000),
                ylim=(1190000, 1194000),
                xticks=[],
                yticks=[],
                aspect="equal",
            )
            for border in ax.spines.values():
                border.set_visible(False)
        axes[row, 0].set_ylabel(
            f"{hour - 1:02d}–{hour:02d} UTC", color=ink, fontsize=12, weight="bold"
        )
    fig.colorbar(mesh, cax=fig.add_axes([0.929, 0.165, 0.015, 0.605]), label="m/s", extend="max")
    fig.text(
        0.087,
        0.055,
        "Triangle and line   /   crest and scan axis       Square   /   PAR2 mast       Withheld   /   11 stations within 15 km excluded",
        fontsize=9,
        color=ink,
    )
    fig.text(
        0.087,
        0.027,
        "HICAR from 5 min snapshots. The lidar samples higher, signed line-of-sight winds. Station location from WSL Institute for Snow and Avalanche Research SLF.",
        fontsize=8,
        color=ink,
    )
    fig.savefig(output, dpi=150)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ["core", "ml", "output"]:
        p.add_argument(name, type=Path)
    a = p.parse_args()
    run(a.core, a.ml, a.output)
