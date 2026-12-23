"""Show the difference between a native-cell transect and a shared footprint."""

import sys
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from gates import BINS


def plot(data, dest):
    ink = "#172e3b"
    plt.rcParams.update(
        {
            "text.color": ink,
            "axes.labelcolor": ink,
            "xtick.color": ink,
            "ytick.color": ink,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )
    q = data[(data["shift"] == 0) & (data.flow == "SE")]
    assert len(q) == 6 and q.dx.nunique() == 1
    fig, axs = plt.subplots(1, 2, figsize=(11.4, 5.6), sharey=True)
    fig.subplots_adjust(left=0.087, right=0.976, bottom=0.29, top=0.75, wspace=0.085)
    fig.text(
        0.087,
        0.905,
        "How the sampling footprint affects the crest signal",
        weight="bold",
        fontsize=19,
    )
    fig.text(
        0.087,
        0.848,
        f"Gaudergrat   /   2 May 2022   ·   {q.dx.iloc[0]} m runs   ·   {q.hours.iloc[0]} hourly fields   ·   Upper flow toward SE   ·   Scan clock as UTC",
        fontsize=11,
    )
    for ax, (support, title) in zip(
        axs, [("native", "Native grid cells"), ("LV95_250m", "Same 250 m squares")]
    ):
        ax.set_title(title, loc="left", fontsize=12, weight="bold", pad=10)
        ax.axvspan(-45, 45, color="#eaf0ef")
        ax.axvline(0, color="#8faaa7", lw=1, ls="--")
        for model, color in zip(
            ["HICAR", "MLWind withheld", "MLWind full"], ["#124675", "#bf4a12", "#087761"]
        ):
            row = q[(q.support == support) & (q.model == model)].iloc[0]
            y = row[[str(i) for i in BINS]].to_numpy(dtype=float)
            assert np.isfinite(y).all()
            ax.plot(BINS, y, color=color, label=model, lw=2.2, marker="o", ms=5)
        ax.set(xticks=BINS, xlabel="Distance along flow from crest (m)")
        ax.grid(axis="y", alpha=0.2)
        ax.margins(y=0.16)
    axs[0].set_ylabel("Mean 10 m wind speed (m/s)")
    fig.legend(
        *axs[0].get_legend_handles_labels(),
        ncol=3,
        loc="lower center",
        bbox_to_anchor=(0.5, 0.105),
        frameon=False,
    )
    fig.text(
        0.087,
        0.072,
        "Each point averages a 90 m transect segment. The shaded band marks the crest segment. Eleven nearby stations were withheld.",
        fontsize=9,
    )
    fig.text(
        0.087,
        0.029,
        "These are modelled scalar speeds. The horizontal lidar beam passes above 10 m and measures only the radial component.",
        fontsize=9,
    )
    fig.savefig(dest, dpi=155)
    plt.close(fig)


if __name__ == "__main__":
    plot(pd.read_csv(sys.argv[1]), sys.argv[2])
