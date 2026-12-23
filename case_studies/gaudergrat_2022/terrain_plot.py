"""Plot the fixed 8 km boundary buffers over actual 200 m terrain."""

import sys
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource, LinearSegmentedColormap
from matplotlib.patches import Rectangle

dem, core, dest = sys.argv[1:]
d = np.load(dem)
c = np.load(core)
fig, axes = plt.subplots(1, 3, figsize=(14, 5.7))
fig.subplots_adjust(left=0.05, right=0.98, bottom=0.19, top=0.805, wspace=0.13)
ink = "#142e38"
fig.text(
    0.05,
    0.913,
    "How much of the valley system fits inside the terrain buffer?",
    fontsize=19,
    weight="bold",
    color=ink,
)
fig.text(
    0.05,
    0.852,
    "Gaudergrat   /   200 m HICAR terrain   ·   Distances in km from the crest   ·   North is up",
    fontsize=11,
    color=ink,
)
cm = LinearSegmentedColormap.from_list(
    "relief", ["#4d7658", "#c7cc8d", "#b7a280", "#eee7d9", "#ffffff"]
)
for ax, km in zip(axes, [32, 48, 64]):
    z = d[f"topo{km}"]
    w = d[f"topo_blend_weight{km}"]
    r = km / 2
    ext = [-r - 0.1, r + 0.1, -r - 0.1, r + 0.1]
    img = LightSource(azdeg=315, altdeg=38).shade(
        z[::-1], cmap=cm, vmin=500, vmax=3300, dx=200, dy=200, blend_mode="soft"
    )
    ax.imshow(img, extent=ext)
    ax.imshow(
        np.ones_like(w),
        origin="lower",
        extent=ext,
        cmap="Blues",
        vmin=0,
        vmax=1,
        alpha=0.52 * (1 - w),
    )
    for h, clr in [(r - 8, "#004b6f"), (4, "#ab3127")]:
        ax.add_patch(Rectangle((-h, -h), 2 * h, 2 * h, fill=False, edgecolor=clr, lw=1.7))
    ax.scatter(0, 0, marker="^", color="#ab3127", s=55, edgecolor="white", lw=0.8)
    for name, label, ha in [
        ("ARO", "Arosa", "right"),
        ("DAV", "Davos", "left"),
        ("SLFKL2", "Madrisa", "left"),
    ]:
        i = np.flatnonzero(c["station"] == name)[0]
        x, y = c["sx"][i] / 1000, c["sy"][i] / 1000
        ax.scatter(x, y, s=16, c=ink, edgecolor="white", lw=0.5)
        ax.annotate(
            label,
            (x, y),
            xytext=(4 if ha == "left" else -4, 3),
            textcoords="offset points",
            ha=ha,
            fontsize=8.5,
            color=ink,
            bbox=dict(facecolor="white", edgecolor="none", alpha=0.78, pad=1),
        )
    ax.set_title(
        f"{km} km domain   ·   {km - 16} km interior",
        loc="left",
        weight="bold",
        color=ink,
        fontsize=11,
    )
    ticks = np.arange(-r, r + 1, r / 2)
    ax.set(xticks=ticks, yticks=ticks, xlim=(-r, r), ylim=(-r, r))
    ax.tick_params(labelsize=9)
fig.text(0.05, 0.09, "Blue outline   /   unblended terrain", color="#004b6f", weight="bold")
fig.text(
    0.365, 0.09, "Red square   /   shared 8 km evaluation area", color="#ab3127", weight="bold"
)
fig.text(0.75, 0.09, "Triangle   /   Gaudergrat", color=ink, weight="bold")
fig.text(
    0.05,
    0.035,
    "Each panel uses a different map scale. Elevations from Copernicus GLO-30 transition to REA-L terrain in the outer 8 km.",
    fontsize=9,
    color=ink,
)
fig.savefig(dest, dpi=155)
