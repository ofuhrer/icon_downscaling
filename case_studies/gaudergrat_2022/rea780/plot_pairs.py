"""Plot full-profile comparisons and independent scalar-speed checks."""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

INK = "#112e3a"
COLORS = dict(obs=INK, H250="#c66317", H100="#a95591", I509="#818696",
              I255="#06827e", R255="#93438b", R127="#2252b5", withheld250="#8455a7")
NAMES = dict(obs="Observed", H250="HICAR 250", H100="HICAR 100", I509="ICON 509",
             I255="ICON 255", R255="ICON 255*", R127="ICON 127*", withheld250="MLWind 250")
STYLES = dict(obs="-", H250="--", H100=":", I509="--", I255="-", R255="--", R127="-", withheld250="-.")
BINS = np.arange(-270, 271, 90)
plt.rcParams.update({"text.color": INK, "axes.labelcolor": INK, "xtick.color": INK,
                     "ytick.color": INK, "axes.titlecolor": INK, "axes.titlelocation": "left",
                     "axes.spines.right": False, "axes.spines.top": False,
                     "axes.edgecolor": "#9dabb2", "axes.titleweight": "bold",
                     "font.size": 10, "axes.titlesize": 11, "axes.titlepad": 10})


def head(fig, title, sub, labels):
    fig.text(.075, .934, title, fontsize=18, weight="bold")
    fig.text(.076, .889, sub, fontsize=11)
    lines = [Line2D([], [], color=COLORS[k], lw=2.5, ls=STYLES[k], label=NAMES[k]) for k in labels]
    fig.legend(handles=lines, loc="upper left", bbox_to_anchor=(.067, .875),
               frameon=False, ncol=len(labels), columnspacing=1.35)


def line(ax, x, y, name):
    ax.plot(x, y, color=COLORS[name], lw=2.4 if name == "obs" else 2.1,
            marker="o" if name == "obs" else None, ms=4, ls=STYLES[name],
            zorder=5 if name == "obs" else 3)


def style(ax, center=True):
    ax.grid(axis="y", alpha=.18)
    if center:
        ax.axvline(0, color="#98a9ae", lw=1, ls=":")
        ax.set(xticks=BINS, xlim=(-285, 285))


def radial(source, target):
    df = pd.read_csv(source / "profiles.csv")
    primary = df.query("test == 'primary' and shift == 0 and mode != 'reference'")
    labels = [k for k in COLORS if k in primary.columns and k != "H100"]
    fig, axes = plt.subplots(2, 2, figsize=(12.3, 8.3), sharex=True, sharey=True)
    fig.subplots_adjust(left=.078, right=.97, top=.763, bottom=.18, wspace=.11, hspace=.30)
    head(fig, "Gaudergrat   /   Wind along the lidar beams",
         "Mean signed radial velocity across paired scans   ·   2–3 May 2022   ·   Scan clock as UTC   ·   Grid spacing in metres", labels)
    for col, (flow, title) in enumerate([("SE", "2 May, toward SE"), ("NW", "3 May, toward NW")]):
        for r, (mode, view) in enumerate([("RHE", "2,306 m"), ("RHI", "2,370 ± 30 m")]):
            ax = axes[r, col]
            sel = primary[(primary.flow == flow) & (primary["mode"] == mode)]
            sel = sel[sel.groupby("event").event.transform("size") == 7]
            p = sel.groupby("offset_m")[labels].mean().reindex(BINS)
            for name in labels:
                line(ax, BINS, p[name], name)
            ax.axhline(0, color=INK, lw=.8)
            style(ax)
            ax.set_title(f"{title}    /    {view} ASL    ·    {sel.event.nunique()} scans")
            if not col:
                ax.set_ylabel("Radial velocity (m/s)")
            if r:
                ax.set_xlabel("Upwind  ←   Crest distance (m)   →  Lee")
    fig.text(.078, .061, "Positive values follow the observed upper flow. A negative value means the opposite radial direction. Only complete profiles enter each mean.")
    fig.text(.078, .032, "* Weaker lateral relaxation (0.02 vs 0.075)   ·   Reynolds et al., EnviDat 481   ·   Matched gates in 90 m bins at the measured beam height and time", fontsize=9)
    fig.savefig(target / "gaudergrat-lidar.png", dpi=160)
    plt.close(fig)


def speed(source, target):
    m = pd.read_csv(source / "stations.csv")
    a = pd.read_csv(source / "scalar.csv").query("support == 'LV95_250m' and shift == 0").copy()
    a = a[a.model.isin(["HICAR", "ICON"]) | ((a.model == "MLWind withheld") & (a.dx == 250))]
    a.loc[a.model == "MLWind withheld", "run"] = "withheld250"
    labels = ["obs"] + [k for k in ["H250", "I509", "I255", "R255", "R127", "withheld250"] if k in set(a.run)]
    fig, axes = plt.subplots(2, 2, figsize=(12.3, 8.3), sharey="row")
    fig.subplots_adjust(left=.078, right=.97, top=.763, bottom=.184, wspace=.11, hspace=.37)
    head(fig, "Gaudergrat   /   Hourly wind speed at 10 m",
         "Scalar speed   ·   2–3 May 2022   ·   MLWind with 11 local stations withheld   ·   Grid spacing in metres", labels)
    for col, (day, flow) in enumerate([(2, "SE"), (3, "NW")]):
        ax = axes[0, col]
        p = a[a.flow == flow].set_index("run")
        for name in labels[1:]:
            line(ax, BINS, p.loc[name, list(map(str, BINS))].to_numpy(float), name)
        style(ax)
        ax.set_title(f"{day} May, toward {flow}    /    Ridge transect, {p.hours.iloc[0]} event hours")
        ax.set_xlabel("Upwind  ←   Crest distance (m)   →  Lee")
        ax = axes[1, col]
        q = m[(m.station == "WFJ") & (m.hour//24 == day-2)]
        hh = np.sort(q.hour.unique())
        for name in labels:
            key = "obs" if name == "obs" else "speed"
            v = q[q.run == (labels[1] if name == "obs" else name)].set_index("hour")
            line(ax, hh % 24, v.loc[hh, key], name)
        ax.set(xticks=hh % 24, xlabel="Hour ending (UTC)")
        ax.set_title(f"{day} May    /    Weissfluhjoch station (WFJ)")
        style(ax, False)
    for ax in axes[:, 0]:
        ax.set_ylabel("Mean speed (m/s)")
    fig.text(.078, .070, "Top   ·   Common 250 m LV95 cells, averaged over distinct scan hours.   * Weaker lateral relaxation (0.02 vs 0.075).")
    fig.text(.078, .038, "Bottom   ·   Station measurements and native-cell predictions. WFJ was absent from the MLWind training sites. The dates were in training.")
    fig.savefig(target / "gaudergrat-speed.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    for figure in (radial, speed):
        figure(Path(sys.argv[1]), Path(sys.argv[2]))
