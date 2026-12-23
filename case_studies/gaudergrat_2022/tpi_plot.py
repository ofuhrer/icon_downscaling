"""Plot the paired TPI experiment on common spatial and observational support."""

from pathlib import Path
import sys

import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

from snapshots import INK, MUTED, PALETTE
from valley_report import corridor, hour, speed

BLUE = "#285c9f"
RED = "#b54415"
GREEN = "#006b61"
LINES = [
    ("obs", "Measured", INK, "o", "-"),
    ("TPI_on", "TPI on", BLUE, "s", "--"),
    ("TPI_off", "TPI off", RED, "D", "-"),
]


def style(fig, box):
    ax = fig.add_axes(box)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#dee6ea")
    ax.tick_params(length=0, labelsize=10, colors=MUTED, pad=6)
    ax.spines[:].set_visible(False)
    return ax


def legend(fig, y, rea=False):
    lines = LINES + ([("rea10", "REA-L", GREEN, "", "dotted")] if rea else [])
    entries = [
        Line2D([], [], color=c, lw=2.2, ls=ls, marker=m, label=t, ms=5) for _, t, c, m, ls in lines
    ]
    fig.legend(
        handles=entries,
        ncol=len(lines),
        frameon=False,
        loc="center right",
        bbox_to_anchor=(0.965, y),
        fontsize=11,
        labelcolor=INK,
    )


def text(fig, x, y, s, size=11, c=INK, bold=False):
    fig.text(x, y, s, size=size, color=c, weight="bold" if bold else "normal")


def valleys(dest, folder, ids):
    d = dict(np.load("native.npz"))
    mask = corridor(d)
    fig = plt.figure(figsize=(13.4, 10.8))
    text(
        fig,
        0.055,
        0.957,
        "GAUDERGRAT    /    2–3 MAY 2022    •    200 m HICAR    •    DIRECTIONAL Sx ON    •    THERMAL OFF",
        10,
        GREEN,
        True,
    )
    text(fig, 0.055, 0.906, "Valley winds with and without TPI damping", 22, INK, True)
    text(
        fig,
        0.055,
        0.871,
        "2 May, 14–15 UTC    /    Hourly mean wind speed at 10 m    /    Northern 16 × 8 km    /    Dashed outline marks 500 valley cells",
        11,
        MUTED,
    )
    speeds = [hour(speed(np.load("surface.npz")["uv"]), 6)[14]]
    for job in ids:
        with np.load(folder / f"run-{job}.npz") as f:
            speeds.append(hour(speed(f["surface"]), 12)[14])
    coord = d["axis"] / 1000
    for i, (f, t, c) in enumerate(
        zip(
            speeds,
            ["REA-L   /   native reference", "HICAR   /   TPI on", "HICAR   /   TPI off"],
            [GREEN, BLUE, RED],
        )
    ):
        ax = fig.add_axes([0.055 + i * 0.305, 0.648, 0.283, 0.18])
        im = ax.imshow(
            f,
            extent=[-16.1, 16.1] * 2,
            origin="lower",
            interpolation="nearest",
            cmap=PALETTE,
            vmin=0,
            vmax=7,
        )
        ax.contour(coord, coord, mask, levels=[0.5], colors=INK, linewidths=1.6)
        ax.contour(
            coord, coord, mask, levels=[0.5], colors="white", linestyles="dashed", linewidths=1
        )
        ax.scatter(0.755, 6.161, s=36, color="white", edgecolor=INK, zorder=4)
        ax.text(
            1.05,
            6.6,
            "MMSAS",
            size=9,
            color="white",
            weight="bold",
            path_effects=[pe.withStroke(linewidth=2, foreground=INK)],
        )
        ax.text(
            -7.5,
            0.52,
            f"{f[mask].mean():.2f} m/s   valley mean",
            size=10,
            color="white",
            weight="bold",
            bbox=dict(fc=INK, alpha=0.86, ec="none", pad=3),
        )
        ax.set(xlim=(-8, 8), ylim=(0, 8))
        ax.set_title(t, loc="left", weight="bold", color=c, size=12)
        ax.axis("off")
    b = fig.colorbar(im, cax=fig.add_axes([0.315, 0.624, 0.37, 0.01]), orientation="horizontal")
    b.set_ticks(range(8), labels=["0", "1", "2", "3", "4", "5", "6", "7+ m/s"])
    b.outline.set_visible(False)
    b.ax.tick_params(length=0, colors=MUTED, labelsize=9, pad=3)
    text(fig, 0.055, 0.551, "Hourly wind speed at stations", 16, INK, True)
    legend(fig, 0.557, True)
    text(
        fig,
        0.055,
        0.52,
        "Mast heights are shown next to each site. Model values are at 10 m. Shading marks 09–17 UTC.",
        10,
        MUTED,
    )
    stations = pd.read_csv(dest / "Station-hours.csv")
    for i, (site, name) in enumerate(
        [
            ("MMSAS", "MMSAS   /   6 m, northern valley"),
            ("DAV", "DAV   /   15 m, Davos"),
            ("SRS", "SRS   /   10 m, boundary blend"),
        ]
    ):
        ax = style(fig, [0.083, 0.361 - i * 0.14, 0.846, 0.102])
        q = stations[stations.station == site]
        for j in [9, 33]:
            ax.axvspan(j, j + 8, color="#eaf2f5", zorder=-2)
        ax.axvline(24, color="#aebcc4", lw=1)
        for k, _, c, m, ls in [("rea10", "", GREEN, "", "dotted"), *LINES]:
            ax.plot(
                q.hour - 0.5,
                q[k],
                marker=m,
                ms=3.8 if k == "obs" else 3,
                lw=1.8,
                ls=ls,
                color=c,
                zorder=5 if k == "obs" else 3,
            )
        ax.set_title(name, loc="left", fontsize=11, color=INK, weight="bold")
        ax.set(xlim=(0, 41), ylim=(0, 7), yticks=[0, 2, 4, 6], xticks=[])
        ax.set_ylabel("m/s", rotation=0, labelpad=23, color=MUTED)
        if i == 2:
            ax.set_xticks(
                [0, 6, 12, 18, 24, 30, 36, 41],
                ["2 May 00", "06", "12", "18", "3 May 00", "06", "12", "17"],
            )
    text(
        fig,
        0.055,
        0.018,
        "Hourly means centred on the interval   •   MMSAS from SEK WmeanH   •   DAV and SRS from MeteoSwiss SwissMetNet",
        10,
        MUTED,
    )
    fig.savefig(dest / "Valley.png", dpi=165)
    plt.close(fig)


def ridge(dest):
    fig = plt.figure(figsize=(13, 8.9))
    text(
        fig,
        0.055,
        0.947,
        "GAUDERGRAT    /    17 MATCHED LIDAR CROSSINGS    •    SIGNED RADIAL VELOCITY",
        10,
        GREEN,
        True,
    )
    text(fig, 0.055, 0.887, "Windward slope, crest and lee", 23, INK, True)
    legend(fig, 0.899)
    text(
        fig,
        0.055,
        0.838,
        "Positive follows the observed flow aloft. The model is sampled on the lidar beam at each scan time. Units are m/s.",
        11,
        MUTED,
    )
    p = pd.read_csv(dest / "Profiles.csv")
    ev = pd.read_csv(dest / "Lidar-crossings.csv")
    for i, (direction, title) in enumerate(
        [
            ("SE", "2 May   /   toward SE   •   12 scans"),
            ("NW", "3 May   /   toward NW   •   5 scans"),
        ]
    ):
        x = 0.084 + i * 0.48
        ax = style(fig, [x, 0.51, 0.384, 0.245])
        ax.set_title(title, color=INK, weight="bold", pad=14, size=13, loc="left")
        q = p[p.flow == direction]
        ax.axvspan(-45, 45, color="#eaf2f5", zorder=-1)
        ax.axhline(0, color="#96aab5")
        for k, _, c, m, ls in LINES:
            v = q.groupby("offset_m")[k].mean()
            ax.plot(
                v.index,
                v,
                marker=m,
                ms=6,
                lw=2.1,
                color=c,
                ls=ls,
                markerfacecolor="white" if k == "TPI_on" else c,
            )
        ax.set(xlim=(-300, 300), ylim=(-1.55, 3.05), yticks=[-1, 0, 1, 2, 3])
        ax.set_xticks([-270, 0, 270], ["Windward   −270 m", "Crest", "Lee   +270 m"])
    text(fig, 0.055, 0.405, "Crest minus lee for each crossing", 16, INK, True)
    text(
        fig,
        0.055,
        0.362,
        "Above zero means wind weakens downwind of the crest. Times are the original scan labels.",
        11,
        MUTED,
    )
    for i, direction in enumerate(["SE", "NW"]):
        ax = style(fig, [0.084 + i * 0.48, 0.128, 0.384, 0.186])
        f = (
            ev[ev.flow == direction]
            .pivot(index="event", columns="run", values="deficit")
            .sort_index()
        )
        ax.axhline(0, color="#889ea9", lw=1.2)
        for j, (k, _, c, m, ls) in enumerate(LINES):
            ax.scatter(
                np.arange(len(f)) + 0.19 * (j - 1),
                f[k],
                marker=m,
                s=34,
                color=c,
                edgecolors="white",
                linewidths=0.6,
                zorder=4,
            )
        ax.set_xticks(np.arange(len(f)), pd.to_datetime(f.index).strftime("%H:%M"), rotation=40)
        ax.set_ylim(min(-1.15, ev.deficit.min() - 0.35), max(1.15, ev.deficit.max() + 0.35))
        ax.set_xlim(-0.55, len(f) - 0.45)
    text(
        fig,
        0.055,
        0.029,
        "Seven 90 m bins per crossing   •   Heights above ground vary along the beam   •   Each direction is represented by one day",
        10,
        MUTED,
    )
    fig.savefig(dest / "Ridge.png", dpi=165)
    plt.close(fig)


if __name__ == "__main__":
    dest, folder = map(Path, sys.argv[1:3])
    valleys(dest, folder, sys.argv[3:5])
    ridge(dest)
