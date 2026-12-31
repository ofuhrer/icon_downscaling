"""Draw the verified 250 m terrain comparison and the two national pilot samples."""

from pathlib import Path
import os
import sys

import numpy as np
import pandas as pd

from .produce import digest
from .publish import write_text
from .terrain_warning import SITES

MAP = "2c7f4e78e969fa5ecd33c526aebfde18c7efb4818812c1c6b1abc2e6e3f31ba5"


def render(root):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    from matplotlib.colors import ListedColormap
    import rasterio

    src = root / "terrain_support.tif"
    data = root / "sites.csv"
    if (
        digest(data) != SITES
        or digest(src) != MAP
        or src.with_suffix(".tif.ready").read_text().strip() != MAP
    ):
        raise ValueError("unverified map or stations")
    frame = pd.read_csv(data)
    sites = frame[frame.year == 2019].set_index("site")
    with rasterio.open(src) as f:
        surface = f.read(1, masked=True)
        extent = np.array(f.bounds)[[0, 2, 1, 3]] / 1000
        for row in frame.itertuples():
            np.testing.assert_allclose(
                surface[f.index(row.easting, row.northing)], row.cell, rtol=1e-6
            )
    total = surface.count()
    unusual = int((surface > 1).sum())
    ink = "#153449"
    muted = "#476275"
    orange = "#c4551e"
    colors = ["#d0e4e6", "#78b2bd", "#dd783b"]
    fig = plt.figure(figsize=(12, 7.55), facecolor="white")

    def text(x, y, s, size=10, c=ink, bold=False, **kw):
        fig.text(
            x,
            y,
            s,
            fontsize=size,
            color=c,
            fontweight="bold" if bold else "normal",
            va="center",
            **kw,
        )

    def box(x, y, w, h, c):
        fig.add_artist(
            Rectangle((x, y), w, h, transform=fig.transFigure, facecolor=c, edgecolor="none")
        )

    text(0.04, 0.945, "SWISS WIND ANALYSIS     /     250 m     /     LV95", 10, muted, True)
    text(0.04, 0.886, "Where does the training network have few terrain analogues?", 20, ink, True)
    text(
        0.04,
        0.834,
        "Each cell is compared with calibration sites using elevation and topographic position at 500 m and 2 km.",
        11,
        muted,
    )
    box(0.04, 0.794, 0.92, 0.0016, "#cedadf")
    ax = fig.add_axes([0.024, 0.208, 0.61, 0.548])
    bins = (surface > 0.5).astype(int) + (surface > 1).astype(int)
    ax.imshow(
        bins,
        cmap=ListedColormap(colors),
        vmin=0,
        vmax=2,
        extent=extent,
        origin="upper",
        interpolation="nearest",
    )
    ax.scatter(
        sites.easting / 1000,
        sites.northing / 1000,
        s=24,
        c=ink,
        edgecolors="white",
        linewidths=0.85,
    )
    for key, label, xy in [
        ("VSMAD", "Mattmark", (2678, 1073)),
        ("SLFFLU", "Flüela Hospiz", (2825, 1230)),
        ("CHA", "Chasseral", (2517, 1265)),
    ]:
        t = sites.loc[key]
        pos = t.easting / 1000, t.northing / 1000
        ax.annotate(
            label,
            xy=pos,
            xytext=xy,
            fontsize=9,
            color=ink,
            ha="center",
            va="center",
            weight="bold",
            bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="none", alpha=0.95),
            arrowprops=dict(arrowstyle="-", color=ink, lw=0.95, shrinkB=4),
        )
    ax.plot([2485, 2535], [1084, 1084], lw=2, color=ink)
    ax.text(2510, 1090, "50 km", ha="center", color=muted, fontsize=9)
    ax.set(xlim=(2468, 2860), ylim=(1059, 1310))
    ax.set_axis_off()
    text(0.043, 0.764, "Terrain distance relative to the training threshold", 11, ink, True)
    for x, c, name in zip([0.043, 0.2, 0.35], colors, ["≤ 0.5", "0.5 to 1", "> 1   Flagged"]):
        box(x, 0.197, 0.018, 0.024, c)
        text(x + 0.026, 0.209, name, 10)
    text(0.496, 0.209, "●  Test station", 10)
    box(0.646, 0.196, 0.001, 0.559, "#cedadf")
    text(0.671, 0.738, f"{unusual / total:.1%} of Swiss cells flagged", 15, orange, True)
    text(0.671, 0.695, f"{unusual:,} of {total:,} grid centres", 10, muted)
    text(0.671, 0.627, "Hourly wind speed MAE (m/s)", 11, ink, True)
    text(0.875, 0.577, "2019", 10, muted, True, ha="right")
    text(0.952, 0.577, "2023", 10, muted, True, ha="right")
    text(0.671, 0.42, "Coverage of nominal 90% limits", 11, ink, True)
    for idx, flag in enumerate([True, False]):
        m = frame[(frame.cell > 1) == flag]
        label = ("Flagged" if flag else "Other") + f"  ·  {m.site.nunique()} sites"
        for y in [0.53, 0.366]:
            text(0.671, y - 0.049 * idx, label, 10, orange if flag else ink, True)
        for year, x in [(2019, 0.875), (2023, 0.952)]:
            s = m[m.year == year]
            text(x, 0.53 - 0.049 * idx, f"{s.mae.mean():.2f}", 11, ha="right")
            text(x, 0.366 - 0.049 * idx, f"{s.covered.sum() / s.n.sum():.1%}", 11, ha="right")
    text(
        0.671,
        0.249,
        "Mattmark and Flüela Hospiz fall below the\nthreshold despite frequent strong-wind misses.",
        9.5,
        muted,
        linespacing=1.5,
    )
    box(0.04, 0.156, 0.92, 0.0016, "#cedadf")
    text(
        0.04,
        0.113,
        "Threshold   |   90th percentile of distances to the tenth nearest terrain analogue among 379 training sites, excluding self.",
        9.5,
        muted,
    )
    text(
        0.04,
        0.073,
        "Verification   |   24 days per year at 48 held-out sites. Errors weight sites equally. Coverage counts available hourly reports.",
        9.5,
        muted,
    )
    text(
        0.04,
        0.033,
        "The flag describes terrain representation only. Wind prediction errors can also be large in well-represented terrain.",
        9.5,
        ink,
        True,
    )
    path = Path("terrain_support.png")
    temp = path.with_suffix(".partial.png")
    if path.exists() or temp.exists() or path.with_suffix(".png.ready").exists():
        raise ValueError("use a fresh destination")
    fig.savefig(temp, dpi=200)
    plt.close(fig)
    image = plt.imread(temp)
    if image.shape[:2] != (1510, 2400) or not np.isfinite(image).all():
        raise ValueError("unexpected figure output")
    os.replace(temp, path)
    write_text(path.with_suffix(".png.ready"), digest(path) + "\n")


if __name__ == "__main__":
    render(Path(sys.argv[1]))
