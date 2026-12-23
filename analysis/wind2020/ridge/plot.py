"""Draw the observed contrasts separately from continuous gridded profiles."""

import os
from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
import pandas as pd

out = Path(os.environ["OUT"])
ink = "#122e40"
slate = "#405f70"
colors = {
    "IMIS": ink,
    "HICAR": "#cf4b18",
    "MLWind grid": "#1165ae",
    "MLWind withheld": "#008272",
    "REA-L": "#84669b",
}
marks = dict(zip(colors, "osD^X"))
plt.rcParams.update(
    {
        "font.size": 10.5,
        "text.color": ink,
        "axes.labelcolor": slate,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": False,
        "axes.edgecolor": "#cddce1",
        "xtick.color": slate,
        "ytick.color": slate,
        "xtick.major.size": 0,
        "ytick.major.size": 0,
    }
)
credit = "IMIS  ·  WSL Institute for Snow and Avalanche Research SLF  ·  www.slf.ch  ·  doi.org/10.16904/envidat.406  ·  CC BY 4.0"


def panel(ax, title, sub):
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#dae4e8", lw=0.8)
    ax.text(0, 1.16, title, transform=ax.transAxes, fontsize=13, weight="bold")
    ax.text(0, 1.055, sub, transform=ax.transAxes, fontsize=10, color=slate)


def legend(fig, y, sources):
    fig.legend(
        handles=[
            Line2D([], [], marker=marks[k], lw=0, ms=8, color=colors[k], label=k) for k in sources
        ],
        loc="center left",
        bbox_to_anchor=(0.044, y),
        ncol=len(sources),
        frameon=False,
        handletextpad=0.1,
        columnspacing=1.3,
    )


def main():
    a = pd.read_csv(out / "scores.csv")
    e = pd.read_csv(out / "intervals.csv")
    sections = pd.read_csv(out / "sections.csv")
    f, axes = plt.subplots(2, 2, figsize=(13.4, 9.3))
    f.subplots_adjust(left=0.075, right=0.969, top=0.795, bottom=0.144, wspace=0.225, hspace=0.67)
    f.text(
        0.055,
        0.946,
        "How quickly does the wind weaken away from the crest?",
        fontsize=21,
        weight="bold",
    )
    f.text(
        0.055,
        0.91,
        "Swiss Alps   /   2020     •     19 IMIS pairs     •     17,202 simultaneous pair-hours with cross-ridge flow",
        fontsize=11.5,
        color=slate,
    )
    legend(f, 0.869, colors)
    for i, role in enumerate(["windward", "lee"]):
        ax = axes[0, i]
        g = a[(a.sector == role) & (a.group == "all")].set_index("source")
        n = g.n.iloc[0]
        panel(
            ax,
            ["Windward slope to crest", "Crest to lee slope"][i],
            f"{n:,} pair-hours   ·   95% intervals from 72-hour weather blocks",
        )
        for j, k in enumerate(colors):
            h = e[(e.sector == role) & (e.source == k)].set_index("metric")
            line = h.loc[["flank", "crest"][:: 1 if i == 0 else -1]]
            ax.errorbar(
                np.array([0, 1]) + (j - 2) * 0.045,
                line.value,
                yerr=[line.value - line.lo, line.hi - line.value],
                color=colors[k],
                lw=2,
                marker=marks[k],
                ms=7,
                capsize=3,
            )
        ax.set(
            xticks=[0, 1],
            xticklabels=["Windward flank", "Crest"] if i == 0 else ["Crest", "Lee flank"],
            ylabel="Mean speed (m/s)",
            ylim=(1.5, 6.35),
            xlim=(-0.21, 1.21),
        )
    ax = axes[1, 0]
    panel(
        ax,
        "Flank speed as a share of crest speed",
        "Different pairs in each distance bin   ·   counts below in pair-hours",
    )
    xt = []
    for i, (role, b) in enumerate(
        [
            ("windward", 1200),
            ("windward", 800),
            ("windward", 300),
            ("lee", 300),
            ("lee", 800),
            ("lee", 1200),
        ]
    ):
        g = a[(a.sector == role) & (a.group == "d" + str(b))].set_index("source")
        for j, k in enumerate(colors):
            ax.plot(
                i + (j - 2) * 0.122,
                100 * g.loc[k, "flank_over_crest"],
                marks[k],
                color=colors[k],
                ms=7,
            )
        xt.append({300: "<0.8", 800: "0.8–1.2", 1200: "1.2–1.8"}[b] + "\n" + f"{g.n.iloc[0]:,}")
    ax.axvline(2.5, color="#a9bfc9", lw=1)
    ax.set(
        xticks=range(6),
        xticklabels=xt,
        ylim=(0, 115),
        ylabel="Ratio of means (%)",
        xlabel="Windward  (km)                 Lee  (km)",
    )
    ax = axes[1, 1]
    panel(
        ax,
        "Continuous profiles from the grids only",
        "18 complete transects   ·   origin at the crest mast   ·   flow to the right",
    )
    for k, g in sections.groupby("source"):
        ax.plot(g.offset / 1000, g.speed, color=colors[k], marker=marks[k], lw=2, ms=5)
    ax.axvline(0, color="#a9bfc9", lw=1, zorder=0)
    ax.set(
        ylabel="Mean speed (m/s)",
        xlabel="Distance along the ridge normal (km)",
        ylim=(1.5, 6.15),
        xlim=(-2.05, 2.05),
    )
    f.text(
        0.055,
        0.047,
        "MLWind grid uses the full network. The withheld predictions exclude SLF and nearby inputs during inference. Lines between stations show paired means.",
        fontsize=9.6,
        color=slate,
    )
    f.text(0.055, 0.022, credit, fontsize=9, color=slate)
    f.savefig(out / "ridges.png", dpi=175)
    plt.close(f)


def sites():
    f, (ax, bx) = plt.subplots(1, 2, figsize=(13.4, 5.9))
    f.subplots_adjust(left=0.075, right=0.967, top=0.669, bottom=0.245, wspace=0.25)
    f.text(0.055, 0.91, "Two field sites answer different questions", fontsize=21, weight="bold")
    legend(f, 0.835, [k for k in colors if k != "MLWind withheld"])
    panel(
        ax,
        "Albristhorn   /   2020",
        "Simultaneous masts   ·   SSE inflow   ·   52 hours across 13 days",
    )
    for x in pd.read_csv(out / "albristhorn.csv").query("inflow=='SSE'").itertuples():
        ax.plot(
            [-2.401, 0, 2.629],
            [x.approach, x.crest, x.lee],
            lw=2.2,
            marker=marks[x.model],
            ms=8,
            color=colors[x.model],
        )
    ax.set(
        xticks=[-2.401, 0, 2.629],
        xticklabels=["ADE3\n2.40 km upwind", "FAE1\nCrest", "FAE2\n2.63 km downwind"],
        ylabel="Mean speed (m/s)",
        ylim=(0, 6),
    )
    panel(
        bx,
        "Gaudergrat   /   May 2022",
        "Lidar only   ·   2,340–2,400 m above sea level   ·   no model scores",
    )
    q = pd.read_csv(out / "gaudergrat.csv")
    for sign, g in q[(q.height == 2370) & (q.snr_above == 1)].groupby("radial_sign"):
        bx.plot(
            g.offset,
            g["mean"],
            color=["#754069", "#546f27"][int(sign > 0)],
            lw=2,
            marker="o",
            ls="--" if sign < 0 else "-",
            label=f"{'Negative' if sign < 0 else 'Positive'} aloft  ({g.scans.iloc[0]} scans)",
        )
    bx.legend(
        ncol=2, loc="lower center", frameon=False, fontsize=9.5, handlelength=1.6, columnspacing=1
    )
    bx.set(
        xticks=g.offset,
        ylim=(0, 2),
        xlabel="Offset from crest along scan (m)",
        ylabel="Sign-aligned radial velocity (m/s)",
    )
    f.text(
        0.055,
        0.112,
        "The lidar groups use the sign of the upper radial component. They do not identify local windward and lee sides or measure 10 m wind speed.",
        fontsize=10,
        color=slate,
    )
    f.text(0.055, 0.069, credit, fontsize=9, color=slate)
    f.text(
        0.055,
        0.034,
        "Gaudergrat  ·  Reynolds, Lehning, Mott & Haugeneder (2024)  ·  doi.org/10.16904/envidat.481     /     Terrain  ·  swisstopo",
        fontsize=9,
        color=slate,
    )
    f.savefig(out / "field-sites.png", dpi=175)
    plt.close(f)


if __name__ == "__main__":
    main()
    sites()
