"""Figures for the 18 matched hourly windows. Run on local field_compare output."""

from pathlib import Path
import sys

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np
import pandas as pd

from snapshots import PALETTE
from valley_report import corridor

INK = "#132f3b"
MUTED = "#465f69"
SERIES = [
    ("R127", "ICON", "127 m", "#2d5197"),
    ("C100", "HICAR", "100 m · TPI on", "#087a73"),
    ("O100", "HICAR", "100 m · TPI off", "#bd5117"),
    ("M100", "MLWind", "100 m · full", "#873969"),
    ("W100", "MLWind", "100 m · 11 withheld", "#546470"),
]
plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "text.color": INK,
        "axes.labelcolor": MUTED,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "font.size": 10,
    }
)


def page(title, subtitle):
    fig = plt.figure(figsize=(14, 8.8), facecolor="white")
    fig.text(
        0.044,
        0.952,
        "GAUDERGRAT    /    2–3 MAY 2022                                     HOURLY WIND AT 10 M",
        size=10,
        color="#096e63",
        weight="bold",
    )
    fig.text(0.043, 0.895, title, size=21, weight="bold")
    fig.text(0.044, 0.855, subtitle, color=MUTED, size=12)
    return fig


def terrain(root, out, d):
    fig = page(
        "Where do the strongest winds occur?",
        "Each square covers the same 16 × 16 km. Speeds are area averages on a common 250 m grid, then averaged over nine hours.",
    )
    with np.load(root / "valley/native.npz") as a:
        mask = corridor(a)
        axis = a["axis"] / 1000
    for i, (key, title, sub, _) in enumerate(SERIES):
        x = 0.082 + 0.178 * i
        fig.text(x + 0.084, 0.792, title, weight="bold", ha="center", size=13)
        fig.text(x + 0.084, 0.762, sub, color=MUTED, ha="center")
        for j, label in enumerate(("2 May · 12–21 UTC", "3 May · 08–17 UTC")):
            y = 0.47 - 0.304 * j
            ax = fig.add_axes([x, y, 0.169, 0.169 * 14 / 8.8])
            if not i:
                fig.text(
                    0.056,
                    y + 0.134,
                    label,
                    rotation=90,
                    va="center",
                    ha="center",
                    weight="bold",
                    size=11,
                )
            speed = d[key][9 * j : 9 * j + 9].mean(0)
            im = ax.imshow(
                speed,
                extent=(-8, 8, -8, 8),
                origin="lower",
                vmin=0,
                vmax=4,
                cmap=PALETTE,
                interpolation="nearest",
            )
            for c, w in [(INK, 1.9), ("white", 0.93)]:
                ax.contour(axis, axis, mask.astype(float), levels=[0.5], colors=c, linewidths=w)
            ax.scatter(0, 0, marker="^", facecolor="white", edgecolor=INK, s=40, lw=1.1)
            ax.set(xlim=(-8, 8), ylim=(-8, 8))
            ax.set_axis_off()
            ax.text(
                0.962,
                0.046,
                f"{speed.mean():.2f}",
                transform=ax.transAxes,
                ha="right",
                color="white",
                weight="bold",
                bbox=dict(facecolor=INK, alpha=0.9, edgecolor="none", pad=2),
            )
    bar = fig.add_axes([0.082, 0.096, 0.32, 0.017])
    cb = fig.colorbar(im, cax=bar, orientation="horizontal", ticks=range(5))
    cb.set_ticklabels(["0", "1", "2", "3", "4+ m/s"])
    cb.outline.set_visible(False)
    fig.text(
        0.47, 0.10, "▲  Gaudergrat       White outline   Northern valley, 20 km²", weight="bold"
    )
    fig.text(0.47, 0.064, "North is up. Numbers show the interior mean in m/s.", color=MUTED)
    fig.savefig(out / "gaudergrat-terrain.png", dpi=160)
    plt.close(fig)


def axes(fig, rect):
    ax = fig.add_axes(rect)
    ax.spines[:].set_visible(False)
    ax.grid(axis="y", color="#dce5e7", lw=0.75)
    ax.tick_params(length=0, pad=6)
    ax.set_axisbelow(True)
    return ax


def response(out, d):
    fig = page(
        "Does faster valley wind agree better with the masts?",
        "The upper plots show the same 20 km² northern valley. The lower plots compare individual model cells with each mast.",
    )
    for i, (key, title, sub, color) in enumerate(SERIES):
        x = 0.065 + i * 0.183
        fig.add_artist(
            Rectangle((x, 0.791), 0.021, 0.005, facecolor=color, transform=fig.transFigure)
        )
        fig.text(
            x + 0.026,
            0.786,
            title + " " + sub.split(" · ")[-1],
            weight="bold",
            color=color,
            size=9.6,
        )
    maximum = np.ceil(max(d["north_" + key].max() for key, *_ in SERIES))
    for j, (day, start) in enumerate([(2, 12), (3, 8)]):
        ax = axes(fig, [0.068 + j * 0.48, 0.492, 0.40, 0.212])
        ax.set_title(
            f"{day} May   /   Valley speed in m/s", loc="left", size=12, weight="bold", pad=12
        )
        for key, _, _, c in SERIES:
            ax.plot(
                np.arange(start, start + 9),
                d["north_" + key][j * 9 : j * 9 + 9],
                lw=2,
                marker="o",
                ms=4,
                color=c,
                ls="--" if key == "W100" else "-",
            )
        ax.set(
            ylim=(0, maximum + 0.15), xticks=range(start, start + 9), xlabel="Hour beginning, UTC"
        )
    stations = pd.read_csv(out / "stations.csv")
    order = ["DAV", "MMSAS", "GRDAP", "WFJ", "ARO", "SRS"]
    labels = ["Davos\n15 m", "MMSAS\n6 m", "GRDAP\n2 m", "WFJ\n10 m", "Arosa\n10 m", "SRS\n10 m"]
    for j, (metric, label) in enumerate(
        [("ae", "Mean absolute error"), ("bias", "Mean bias, model minus mast")]
    ):
        ax = axes(fig, [0.068 + j * 0.48, 0.146, 0.40, 0.211])
        ax.set_title(label + " in m/s", loc="left", size=12, weight="bold", pad=12)
        ax.axhline(0, color=MUTED, lw=0.8)
        for i, (key, _, _, c) in enumerate(SERIES):
            scores = stations[stations.run == key].groupby("site")[metric].mean().loc[order]
            ax.bar(np.arange(6) + 0.151 * (i - 2), scores, width=0.142, color=c)
        ax.set_xticks(range(6), labels, size=9)
        ax.set_xlim(-0.49, 5.49)
    fig.text(
        0.048,
        0.043,
        "18 hours per site. No mast-height adjustment. SRS is in the HICAR boundary blend. MLWind uses local observations and these dates were in training.",
        size=10,
        color=MUTED,
    )
    fig.savefig(out / "gaudergrat-response.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    root, out = map(Path, sys.argv[1:])
    with np.load(out / "paired.npz") as d:
        terrain(root, out, d)
        response(out, d)
