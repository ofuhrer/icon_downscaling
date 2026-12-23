"""Show how much of a simulated lee deficit survives at the measured height."""

from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

from gates import BINS
from crossing_plot import COLORS, INK


def plot(folder):
    table = pd.read_csv(folder / "height_profiles.csv")
    data = table[table.flow == "SE"].set_index(["run", "variable"])
    dxs = [dx for dx in COLORS if f"H{dx}" in data.index.get_level_values("run")]
    obs = data.loc[("H250", "obs")]
    fig = plt.figure(figsize=(12, 8.7))
    grid = fig.add_gridspec(
        2,
        2,
        height_ratios=[1, 1.02],
        bottom=0.175,
        top=0.785,
        left=0.09,
        right=0.955,
        hspace=0.68,
        wspace=0.18,
    )
    left = fig.add_subplot(grid[0, 0])
    right = fig.add_subplot(grid[0, 1], sharey=left)
    bottom = fig.add_subplot(grid[1, :])
    fig.text(
        0.076,
        0.915,
        "How deep is the simulated lee shelter?",
        fontsize=19,
        weight="bold",
        color=INK,
    )
    fig.text(
        0.077,
        0.861,
        "2 May   /   12 southeastward crossings   /   Signed velocity at identical horizontal locations and scan times",
        fontsize=11,
        color=INK,
    )
    x = [str(k) for k in BINS]
    for ax, title, field in [
        (left, "10 m above model ground", "radial10"),
        (right, "Horizontal beam at 2,306 m ASL", "beam"),
    ]:
        ax.axvspan(-45, 45, color="#edf2f2")
        for dx in dxs:
            ax.plot(BINS, data.loc[(f"H{dx}", field), x], color=COLORS[dx], lw=2, marker="o", ms=3)
        if ax is right:
            ax.plot(BINS, obs[x], color=INK, lw=2.5, marker="o", ms=4)
        ax.set_xticks(BINS)
        ax.set_title(title, loc="left", pad=9, weight="bold", fontsize=11, color=INK)
        ax.set_xlabel("Distance from crest (m)    ·    Positive downwind", labelpad=7, color=INK)
    left.set_ylabel("Velocity (m/s)", color=INK)
    bottom.axhline(0, color="#71848a", lw=1)
    heights = [10, 30, 60, 100]
    for j, dx in enumerate(dxs):
        u = data.loc[f"H{dx}"].loc[[f"radial{k}" for k in heights] + ["beam"]]
        a = u["drop"].to_numpy()
        pos = np.arange(len(a)) + (j - (len(dxs) - 1) / 2) * 0.075
        bottom.errorbar(
            pos,
            a,
            yerr=np.vstack([a - u.omit_min, u.omit_max - a]),
            marker="o",
            ms=5,
            capsize=3,
            lw=1.55,
            color=COLORS[dx],
            linestyle="none",
        )
    bottom.axvspan(3.5, 4.41, color="#f1f4f4", zorder=-1)
    bottom.errorbar(
        4.25,
        obs["drop"],
        yerr=np.array([[obs["drop"] - obs.omit_min], [obs.omit_max - obs["drop"]]]),
        color=INK,
        marker="D",
        ms=5,
        capsize=3,
        lw=1.7,
    )
    bottom.set_xticks(range(5), ["10 m", "30 m", "60 m", "100 m", "Actual beam"])
    bottom.set_xlim(-0.4, 4.41)
    bottom.set_ylabel("Drop (m/s)", color=INK)
    bottom.set_title(
        "Crest minus velocity 270 m downwind     /     Positive values indicate shelter",
        loc="left",
        weight="bold",
        fontsize=11,
        color=INK,
        pad=10,
    )
    for ax in [left, right, bottom]:
        ax.spines[["right", "top"]].set_visible(False)
        ax.tick_params(length=0, colors=INK, labelsize=9, pad=6)
        ax.grid(axis="y", color="#dce3e5", lw=0.6)
        ax.set_axisbelow(True)
    handles = [Line2D([], [], label="Lidar", marker="D", ms=5, color=INK)]
    handles += [
        Line2D([], [], label=f"HICAR {dx} m", color=COLORS[dx], marker="o", ms=4) for dx in dxs
    ]
    fig.legend(
        handles=handles,
        loc="lower center",
        ncol=len(handles),
        frameon=False,
        bbox_to_anchor=(0.5, 0.077),
    )
    fig.text(
        0.076,
        0.041,
        "The first four heights follow model terrain. Only the beam has measurements. Bars show the range after omitting one hour at a time.",
        fontsize=9,
        color=INK,
    )
    fig.savefig(folder / "heights.png", dpi=175)
    plt.close(fig)


if __name__ == "__main__":
    plot(Path(sys.argv[1]))
