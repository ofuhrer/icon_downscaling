"""Draw the direction-aligned observational cases and both clock interpretations."""

import argparse
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from gates import BINS


def plot(root, run, title):
    p = pd.read_csv(root / "profiles.csv", parse_dates=["event"])
    p = p[(p["mode"] == "RHE") & (p.flow == "SE") & (p.test == "primary")].copy()
    p["clock"] = p.event.dt.strftime("%H:%M")
    p = p[p.groupby(["event", "shift"]).event.transform("size") == 7]
    assert (p.event.dt.day == 2).all()
    order = sorted(set(p.loc[p["shift"] == 0, "clock"]) & set(p.loc[p["shift"] == -1, "clock"]))
    assert {"14:09", "16:39"} <= set(order)
    panels = []
    for shift, key in [(0, "obs"), (0, run), (-1, run)]:
        d = p[p["shift"] == shift].pivot(index="clock", columns="offset_m", values=key)
        panels.append(d.loc[order, BINS].to_numpy())
    fg = "#172e39"
    plt.rcParams.update(
        {
            "axes.spines.right": False,
            "axes.spines.top": False,
            "font.size": 10,
            "text.color": fg,
            "axes.labelcolor": fg,
            "axes.titlecolor": fg,
        }
    )
    fig, axes = plt.subplots(2, 3, figsize=(13, 8.4), gridspec_kw={"height_ratios": [1.22, 1]})
    fig.subplots_adjust(left=0.085, right=0.918, wspace=0.27, hspace=0.46, bottom=0.17, top=0.84)
    fig.text(0.083, 0.947, "Gaudergrat   /   2 May 2022", fontsize=20, weight="bold")
    fig.text(
        0.084,
        0.904,
        title
        + "   ·   2,306 m ASL   ·   Positive radial velocity follows the upper flow toward SE",
        fontsize=11,
    )
    limit = max(2.5, np.ceil(np.nanmax(np.abs(panels)) * 2) / 2)
    labels = ["Lidar", "HICAR   ·   clock as UTC", "HICAR   ·   clock as UTC+1"]
    colors = ["#182838", "#077970", "#c55a11"]
    for ax, data, label in zip(axes[0], panels, labels):
        im = ax.imshow(
            data, aspect="auto", cmap="RdBu_r", vmin=-limit, vmax=limit, interpolation="nearest"
        )
        ax.set_title(label, loc="left", weight="bold", fontsize=11)
        ax.set(yticks=np.arange(len(order)), yticklabels=order, xticks=range(7), xticklabels=BINS)
        ax.set_xlabel("Distance along flow (m)")
        for line in [2.5, 3.5]:
            ax.axvline(line, color="white", lw=1)
        for edge in ax.spines.values():
            edge.set_visible(False)
    axes[0, 0].set_ylabel("Scan clock")
    fig.colorbar(im, cax=fig.add_axes([0.935, 0.541, 0.012, 0.292]), label="m/s")
    for ax, key in zip(axes[1], ["14:09", "16:39", None]):
        ax.axhline(0, lw=0.8, color="#6f777c")
        ax.axvline(0, lw=0.8, color="#a3b0b8", ls="--")
        for data, label, color in zip(panels, labels, colors):
            v = data[order.index(key)] if key else data.mean(0)
            ax.plot(BINS, v, "o-", ms=4, lw=2.2, label=label, color=color)
        ax.set_title(
            key + " scan" if key else f"Mean of {len(order)} scans",
            loc="left",
            weight="bold",
            fontsize=11,
        )
        ax.set(
            xticks=BINS,
            xlabel="Distance along flow (m)",
            ylim=(min(-0.8, np.min(panels) - 0.1), np.max(panels) + 0.18),
        )
        ax.grid(axis="y", alpha=0.17)
    axes[1, 0].set_ylabel("Radial velocity (m/s)")
    fig.legend(
        *axes[1, 0].get_legend_handles_labels(),
        loc="lower center",
        bbox_to_anchor=(0.5, 0.057),
        frameon=False,
        ncol=3,
    )
    fig.text(
        0.084,
        0.034,
        "Crest at 0 m   ·   Negative distance is windward   ·   Negative velocity opposes the reference flow   ·   Reynolds et al. (2024), EnviDat 481",
        fontsize=9,
    )
    fig.savefig(root / (run + ".png"), dpi=155)
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("run")
    p.add_argument("title")
    args = p.parse_args()
    plot(args.root, args.run, args.title)
