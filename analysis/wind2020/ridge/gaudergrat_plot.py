"""Plot lower-beam directional profiles and a same-direction transition."""

import os
from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import numpy as np
from gaudergrat import BINS, COLS

out = Path(os.environ["OUT"])
df = pd.read_csv(out / "scans.csv", parse_dates=["rhe_clock"])
s = pd.read_csv(out / "sensitivity.csv")
g = pd.read_csv(out / "geometry.csv")
ink = "#142f43"
muted = "#486478"
blue = "#006ba3"
orange = "#b44712"
credit = "Reynolds, Lehning, Mott & Haugeneder   /   EnviDat 481     •     Terrain © swisstopo     •     Lidar clock as recorded"
plt.rcParams.update(
    {
        "font.size": 10.5,
        "text.color": ink,
        "axes.labelcolor": muted,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": False,
        "axes.edgecolor": "#ccdae2",
        "xtick.color": muted,
        "ytick.color": muted,
        "xtick.major.size": 0,
        "ytick.major.size": 0,
    }
)


def axis(ax, title, sub):
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#dbe3e7", lw=0.85)
    ax.text(0, 1.17, title, transform=ax.transAxes, weight="bold", fontsize=13)
    ax.text(0, 1.065, sub, transform=ax.transAxes, color=muted, fontsize=10)
    ax.set_xticks(BINS)
    ax.axvline(0, color="#9badb9", lw=1, ls="--")


def profiles():
    fig, axs = plt.subplots(1, 2, figsize=(12.9, 5.9))
    fig.subplots_adjust(left=0.075, right=0.97, bottom=0.275, top=0.69, wspace=0.2)
    fig.text(
        0.048,
        0.914,
        "A crest maximum in one direction, a flatter approach in the other",
        fontsize=18.5,
        weight="bold",
    )
    fig.text(
        0.048,
        0.847,
        "Gaudergrat   /   1–9 May 2022     •     Lower beam at 2,306 m above sea level     •     Shading shows the range after omitting one day at a time",
        fontsize=10.5,
        color=muted,
    )
    for ax, sign, color in zip(axs, [1, -1], [blue, orange]):
        xx = df[df.accepted & (sign * df.upper_reference > 0)]
        y = xx[COLS].to_numpy()[:, ::sign] * sign
        day = xx.rhe_clock.dt.day.to_numpy()
        a = np.array([y[day != i].mean(0) for i in np.unique(day)])
        avg = y.mean(0)
        axis(
            ax,
            ("Away from lidar   /   toward NW" if sign == 1 else "Toward lidar   /   toward SE"),
            f"{len(y)} sweeps on {len(set(day))} days   ·   mean radial component",
        )
        ax.fill_between(BINS, a.min(0), a.max(0), color=color, alpha=0.16)
        ax.plot(BINS, avg, marker="o", ms=6.5, lw=2.5, color=color)
        ax.set(
            ylim=(0, 1.89),
            yticks=np.arange(0, 1.81, 0.3),
            xlabel="Offset in the direction of flow aloft (m)",
        )
        for i in [0, 3, 6]:
            ax.annotate(
                f"{avg[i]:.2f}",
                (BINS[i], avg[i]),
                xytext=(0, 11),
                textcoords="offset points",
                ha="center",
                weight="bold",
                color=color,
            )
    axs[0].set_ylabel("Sign-aligned radial velocity (m/s)")
    fig.text(
        0.048,
        0.118,
        "Zero marks the ridge. The beam passes about 36 m above the crest and 121–142 m above the outer flanks. Only the along-beam component is measured.",
        fontsize=10,
        color=muted,
    )
    fig.text(0.048, 0.062, credit, fontsize=9, color=muted)
    fig.savefig(out / "direction.png", dpi=175)
    plt.close(fig)


def transition():
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(12.9, 6.2), gridspec_kw={"width_ratios": [1.12, 1]})
    fig.subplots_adjust(left=0.075, right=0.97, bottom=0.25, top=0.70, wspace=0.23)
    fig.text(
        0.048,
        0.915,
        "2 May   /   The flow weakens and changes sign past the crest",
        fontsize=18,
        weight="bold",
    )
    fig.text(
        0.048,
        0.85,
        "The upper scan still indicates southeastward motion. On the lower beam, a weak opposing component appears 180–270 m beyond the ridge.",
        fontsize=10.5,
        color=muted,
    )
    axis(ax, "Individual lower sweeps", "Positive values indicate motion toward the lidar")
    ax.axhline(0, color="#647a8b", lw=1)
    for hs, color in zip(["14:09", "16:09", "16:39", "17:09"], [ink, "#18887c", orange, "#8571ad"]):
        v = df[df.rhe_clock.dt.strftime("%d %H:%M") == "02 " + hs].iloc[0]
        ax.plot(
            BINS,
            -v[COLS].values[::-1],
            lw=2.6 if hs == "16:39" else 1.9,
            marker="o",
            ms=5.5,
            label=hs,
            color=color,
        )
    ax.legend(
        ncol=4, loc="upper center", fontsize=9, handlelength=1.4, columnspacing=1.05, frameon=False
    )
    ax.set(
        ylabel="Radial component toward SE (m/s)",
        xlabel="Distance toward lidar from crest (m)",
        ylim=(-0.8, 3.32),
    )
    axis(
        bx,
        "What the beam actually samples",
        "Median terrain by bin   ·   bars span the terrain range",
    )
    x = BINS
    y = 2306 - g.agl_median.values[::-1]
    bx.fill_between(x, y, 2090, color="#dce5e7")
    bx.errorbar(
        x,
        y,
        yerr=[y - 2306 + g.agl_max.values[::-1], 2306 - g.agl_min.values[::-1] - y],
        color="#607d82",
        lw=1.65,
        capsize=4,
        fmt="o-",
    )
    bx.axhline(2306, color=blue, lw=2)
    bx.text(-267, 2317, "Lower sweep at 2,306 m", color=blue, fontsize=10, weight="bold")
    bx.text(-267, 2366, "Vertical scan comparison layer", color=muted, fontsize=10)
    bx.axhspan(2340, 2400, color="#c8e3f1", alpha=0.6)
    bx.set(
        xlim=(-295, 295),
        ylim=(2110, 2405),
        ylabel="Elevation (m above sea level)",
        xlabel="Distance toward lidar from crest (m)",
    )
    fig.text(
        0.048,
        0.107,
        "A reversed radial component could reflect recirculation, flow turning or changing local winds. The single lidar cannot distinguish these explanations.",
        fontsize=10,
        color=muted,
    )
    fig.text(0.048, 0.052, credit, fontsize=9, color=muted)
    fig.savefig(out / "transition.png", dpi=175)
    plt.close(fig)


if __name__ == "__main__":
    profiles()
    transition()
