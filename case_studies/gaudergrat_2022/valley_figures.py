"""Render the May 2022 valley stage comparison and time-matched station diagnostics."""

from pathlib import Path
import sys

import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
import numpy as np
import pandas as pd

from snapshots import PALETTE, INK, MUTED
from valley_report import hour, speed, corridor

OFF = "#205697"
SYNC = "#ba471a"
REA = "#007763"


def label(fig, x, y, msg, size=11, c=INK, bold=False):
    fig.text(x, y, msg, color=c, fontsize=size, weight="bold" if bold else "normal")


def axes(fig, box):
    ax = fig.add_axes(box)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=MUTED, pad=5, labelsize=10)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#dde6eb", lw=0.9)
    return ax


def summary(dest, stage):
    first = stage[stage.hour == 15].set_index("region")
    fig = plt.figure(figsize=(13, 9))
    label(
        fig,
        0.055,
        0.948,
        "GAUDERGRAT     /     2 MAY 2022      •      14–15 UTC      /      200 m",
        11,
        REA,
        True,
    )
    label(fig, 0.055, 0.888, "Where the valley wind weakens", 24, bold=True)
    label(
        fig,
        0.055,
        0.845,
        "Hourly mean 10 m wind speed    •    Northern half of the 16 km interior    •    Dashed outline marks the valley sample",
        11,
        MUTED,
    )
    d = dict(np.load("native.npz"))
    mask = corridor(d)
    tick = d["axis"] * 0.001
    fields = [hour(speed(np.load("surface.npz")["uv"]), 6)[14]]
    for job in [6011554, 6011555]:
        with np.load(f"run-{job}.npz") as r:
            fields.append(hour(speed(r["surface"]), 12)[14])
    for i, (title, f) in enumerate(
        zip(
            [
                "REA-L    /    native 10 m",
                "HICAR    /    thermal off",
                "HICAR    /    thermal on (synced)",
            ],
            fields,
        )
    ):
        ax = fig.add_axes([0.055 + i * 0.305, 0.584, 0.283, 0.205])
        ax.set_title(title, loc="left", color=[REA, OFF, SYNC][i], fontweight="bold", size=12)
        im = ax.imshow(
            f,
            origin="lower",
            extent=[-16.1, 16.1] * 2,
            cmap=PALETTE,
            vmin=0,
            vmax=7,
            interpolation="nearest",
        )
        ax.contour(tick, tick, mask, levels=[0.5], colors=[INK], linewidths=1.6)
        ax.contour(
            tick, tick, mask, levels=[0.5], colors="white", linestyles="dashed", linewidths=1.15
        )
        ax.scatter(0, 6, c="white", s=46, lw=1.3, edgecolor=INK, zorder=4)
        ax.text(
            0.13,
            6.56,
            "P",
            color="white",
            size=10,
            weight="bold",
            path_effects=[pe.withStroke(linewidth=2.3, foreground=INK)],
        )
        ax.plot([-7.35, -5.35], [0.65, 0.65], color="white", lw=2)
        ax.text(
            -6.35,
            1.02,
            "2 km",
            color="white",
            size=9,
            ha="center",
            path_effects=[pe.withStroke(linewidth=2, foreground=INK)],
        )
        ax.set(xlim=(-8, 8), ylim=(0, 8))
        ax.axis("off")
    bar = fig.colorbar(im, cax=fig.add_axes([0.32, 0.548, 0.36, 0.012]), orientation="horizontal")
    bar.outline.set_visible(False)
    bar.set_ticks(range(8), labels=["0", "1", "2", "3", "4", "5", "6", "7+ m/s"])
    bar.ax.tick_params(length=0, colors=MUTED, labelsize=9, pad=3)
    label(fig, 0.055, 0.461, "Lowest-level speed through the control run", 16, bold=True)
    label(
        fig,
        0.055,
        0.425,
        "Mean of 14 and 15 UTC speeds at each stage, in m/s. The final column uses all 13 five-minute samples.",
        11,
        MUTED,
    )
    ax = axes(fig, [0.08, 0.161, 0.856, 0.235])
    names = [
        "Native\nlowest level",
        "Horizontal\nremap",
        "Vertical\nremap",
        "HICAR\nbase",
        "Terrain\ncorrection",
        "Mass\nprojection",
        "10 m\nhourly mean",
    ]
    cols = [
        "native_low",
        "horizontal",
        "prepared",
        "off_base",
        "off_shelter",
        "off_projection",
        "off_final",
    ]
    x = np.arange(len(cols))
    ax.set(xlim=(-0.2, len(x) - 0.8), ylim=(0, 7.2), yticks=[0, 2, 4, 6])
    ax.set_xticks(x, names)
    for region, c, title, offset in [
        ("point", OFF, "P   •   6 km north", 10),
        ("corridor", REA, "Valley   •   500 cells", -15),
    ]:
        v = first.loc[region, cols].astype(float).to_numpy()
        ax.plot(x, v, "o-", lw=2.6, ms=7, color=c, mec="white", label=title)
        for k, val in enumerate(v):
            ax.annotate(
                f"{val:.2f}",
                (k, val),
                xytext=(0, (-16 if region == "point" else 10) if k == 2 else offset),
                textcoords="offset points",
                color=c,
                ha="center",
                weight="bold",
                fontsize=10,
            )
    ax.legend(loc="upper right", ncol=2, frameon=False, labelcolor=INK, fontsize=11)
    label(
        fig,
        0.055,
        0.066,
        "REA-L 10 m is a separate diagnostic. HICAR starts from the atmospheric columns. The terrain step combines directional shelter and valley damping.",
        10,
        MUTED,
    )
    label(
        fig,
        0.055,
        0.037,
        "The stock thermal switch reproduced the control. The right map includes explicit transfers between CPU and GPU.",
        10,
        MUTED,
    )
    fig.savefig(dest / "Valley-trace.png", dpi=175)
    plt.close(fig)


def stations(dest, table):
    fig = plt.figure(figsize=(13, 9))
    label(fig, 0.065, 0.946, "GAUDERGRAT     /     2–3 MAY 2022      •      UTC", 11, REA, True)
    label(fig, 0.065, 0.888, "Hourly wind speed at the stations", 23, bold=True)
    label(
        fig,
        0.065,
        0.842,
        "10 m model wind against observed speed at the listed mast height    •    Shading marks 09–17 UTC    •    m/s",
        11,
        MUTED,
    )
    for i, (key, name) in enumerate(
        [
            ("MMSAS", "MMSAS   /   northern valley, 6 m"),
            ("DAV", "DAV   /   Davos, 15 m"),
            ("SRS", "SRS   /   outer blend, 10 m"),
            ("WFJ", "WFJ   /   high terrain, 10 m"),
        ]
    ):
        a = table[table.station == key]
        ax = axes(fig, [0.087, 0.637 - 0.176 * i, 0.852, 0.126])
        ax.set_title(name, loc="left", color=INK, weight="bold", size=11, pad=5)
        for left in [9, 33]:
            ax.axvspan(left, left + 8, color="#eaf2f5", lw=0, zorder=-2)
        for k, c, desc in [
            ("rea10", REA, "REA-L"),
            ("off", OFF, "Thermal off"),
            ("sync", SYNC, "Thermal on (synced)"),
            ("obs", INK, "Measured"),
        ]:
            ax.plot(
                a.hour - 0.5,
                a[k],
                c=c,
                label=desc,
                ls="--" if k == "rea10" else "-",
                lw=1.7 if k != "obs" else 2.2,
                marker="o" if k == "obs" else None,
                ms=3.5,
            )
        top = max(6, np.ceil(a[["obs", "off", "sync", "rea10"]].values.max() / 2) * 2)
        ax.set(xlim=(0, 41), ylim=(0, top + 0.3), yticks=np.arange(0, top + 1, 2))
        ax.axvline(24, color="#adbcc2", lw=1)
        if i == 0:
            ax.legend(
                ncol=4,
                loc="lower right",
                bbox_to_anchor=(1.01, 1),
                frameon=False,
                labelcolor=INK,
                fontsize=10,
            )
        if i < 3:
            ax.set_xticks([])
        else:
            ax.set_xticks(
                [0, 6, 12, 18, 24, 30, 36, 41],
                ["2 May 00", "06", "12", "18", "3 May 00", "06", "12", "17"],
            )
    label(
        fig,
        0.065,
        0.047,
        "MMSAS from the SEK station archive. DAV, SRS and WFJ from MeteoSwiss SwissMetNet. SRS is outside the unblended interior.",
        10,
        MUTED,
    )
    label(
        fig,
        0.065,
        0.022,
        "Values are centred on each hour. No height adjustment was applied. The control and stock thermal switch produce identical winds.",
        10,
        MUTED,
    )
    fig.savefig(dest / "Station-winds.png", dpi=175)
    plt.close(fig)


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    summary(folder, pd.read_csv(folder / "Wind-stages.csv"))
    stations(folder, pd.read_csv(folder / "Stations.csv"))
