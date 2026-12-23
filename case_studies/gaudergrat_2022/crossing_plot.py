"""Matched flow-relative profiles for both dates, in common sample bins."""

from pathlib import Path
import argparse
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from gates import BINS

INK = "#152e39"
COLORS = {250: "#895ba9", 200: "#d15a1a", 100: "#048075", 50: "#315cb8"}


def plot(root, shift):
    p = pd.read_csv(root / "profiles.csv", parse_dates=["event"])
    names = list(p.columns[p.columns.get_loc("obs") + 1 :])
    assert all(k.startswith("H") and int(k[1:]) in COLORS for k in names)
    p = p[(p["mode"] == "RHE") & (p["shift"] == shift) & (p.test == "primary")].copy()
    p = p[p.groupby("event").event.transform("size") == 7]
    panel = []
    for flow, day, time in [("SE", 2, "16:39"), ("NW", 3, "12:39")]:
        q = p[p.flow == flow]
        if q.empty:
            continue
        assert (q.event.dt.day == day).all()
        means = q.groupby("offset_m")[["obs", *names]].mean()
        snap = q[q.event.dt.strftime("%H:%M") == time].set_index("offset_m").sort_index()
        panel.append((q, means, snap, day, flow, time))
    fig, axes = plt.subplots(
        2, len(panel), figsize=(6.2 * len(panel), 8.4), squeeze=False, sharex=True
    )
    fig.subplots_adjust(left=0.085, right=0.965, top=0.805, bottom=0.198, hspace=0.32, wspace=0.19)
    fig.text(
        0.081,
        0.93,
        "Wind across Gaudergrat in opposing flows",
        weight="bold",
        fontsize=20,
        color=INK,
    )
    clock = "UTC" if shift == 0 else "UTC+1"
    fig.text(
        0.082,
        0.88,
        f"Horizontal lidar beam   /   2,306 m ASL   ·   Model winds projected onto the beam   ·   File clock as {clock}",
        fontsize=11,
        color=INK,
    )
    fig.text(
        0.082,
        0.848,
        "Positive values follow the upper flow. Each panel runs from windward to lee, with the crest at zero.",
        fontsize=10,
        color=INK,
    )
    for j, (q, means, snap, day, flow, time) in enumerate(panel):
        for i, data in enumerate([means, snap]):
            ax = axes[i, j]
            title = (
                f"{day} May   ·   toward {flow}   /   {q.event.nunique()} scans"
                if i == 0
                else f"{day} May   /   {time} scan clock"
            )
            ax.set_title(title, loc="left", fontsize=12, color=INK, weight="bold")
            ax.axvspan(-45, 45, color="#edf2f2")
            ax.axhline(0, color="#88989f", lw=1)
            ax.axvline(0, color="#97a9ac", lw=0.9, ls="--")
            if i == 0:
                for _, r in q.groupby("event"):
                    ax.plot(r.offset_m, r.obs, color="#52707a", lw=0.9, alpha=0.25)
            if data.empty:
                ax.text(
                    0.5,
                    0.5,
                    "Incomplete crossing on matched gates",
                    transform=ax.transAxes,
                    ha="center",
                )
            else:
                for k in ["obs", *names]:
                    is_obs = k == "obs"
                    color = INK if is_obs else COLORS[int(k[1:])]
                    ax.plot(
                        BINS,
                        data.loc[BINS, k],
                        color=color,
                        lw=2.6 if is_obs else 2.0,
                        marker="o" if is_obs else ".",
                        ms=4.8,
                        label="Lidar" if is_obs else f"HICAR {k[1:]} m",
                        zorder=8 if is_obs else 4,
                    )
            ax.set(xticks=BINS)
            if j == 0:
                ax.set_ylabel("Radial velocity (m/s)")
            if i == 1:
                ax.set_xlabel("Distance from crest (m)")
            ax.grid(axis="y", alpha=0.18)
            ax.spines[["right", "top"]].set_visible(False)
    for pair in axes:
        bounds = np.array([ax.get_ylim() for ax in pair])
        for ax in pair:
            ax.set_ylim(bounds[:, 0].min(), bounds[:, 1].max())
    fig.legend(
        *axes[0, 0].get_legend_handles_labels(),
        loc="lower center",
        bbox_to_anchor=(0.5, 0.085),
        ncol=len(names) + 1,
        frameon=False,
    )
    fig.text(
        0.08,
        0.061,
        "Thin lines show individual lidar scans. The upper row averages complete scans. The lower row shows the two observed reversal candidates.",
        fontsize=9,
        color=INK,
    )
    fig.text(
        0.08,
        0.031,
        "Reynolds et al. (2024), EnviDat 481. The two directions occurred on different days. A single lidar measures one component of the flow.",
        fontsize=8.8,
        color=INK,
    )
    fig.savefig(root / ("crossings.png" if shift == 0 else "crossings-shift.png"), dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    a = p.parse_args()
    for shift in [0, -1]:
        plot(a.root, shift)
