"""Compare 10 m scalar speed on native cells and after 250 m area averaging."""

from pathlib import Path
import argparse

import numpy as np
import pandas as pd
from pyproj import Transformer
import matplotlib.pyplot as plt
import matplotlib.patheffects as effects
from matplotlib.lines import Line2D

from crossing_plot import COLORS, INK
from gates import BINS
from surfaces import hourly


def collect(items, times, network):
    for core in items:
        with np.load(core) as d:
            dx = int(d["dx"])
            np.testing.assert_array_equal(d["time"], np.arange(0, 41 * 3600 + 1, 300))
            h = hourly(d)
            axis = d["axis8"]
            edges = np.r_[axis - dx / 2, axis[-1] + dx / 2]
            tr = Transformer.from_crs(str(d["crs"]), 2056, always_xy=True)
            e, n = tr.transform(*np.meshgrid(edges, edges))
            a = np.mean([h[t] for t in times], axis=0)
        k = 4000 // dx
        with np.load(f"mlwind-{dx}.npz") as m:
            np.testing.assert_array_equal(m["t"], 20448 + np.arange(48))
            b = m[network][times, : k * k].mean(axis=0).reshape(k, k)
        x, y = np.meshgrid(
            np.linspace(2778000, 2782000, k + 1), np.linspace(1190000, 1194000, k + 1)
        )
        yield dx, [(e, n, a), (x, y, b)]


def maps(items, root, events, network, sign):
    hours = np.unique(events.hour[events.sign == sign])
    fields = list(collect(items, hours, network))
    direction = "2 May   ·   towards SE" if sign == -1 else "3 May   ·   towards NW"
    fig, axes = plt.subplots(2, len(items), figsize=(3.4 * len(items) + 1.8, 8.6), squeeze=False)
    fig.subplots_adjust(left=0.092, right=0.976, bottom=0.173, top=0.815, wspace=0.046, hspace=0.07)
    fig.text(
        0.047, 0.925, "Gaudergrat    /    Wind speed at 10 m", fontsize=19, weight="bold", color=INK
    )
    fig.text(
        0.047,
        0.865,
        f"{direction}   /   {len(hours)} hourly means   /   MLWind {network}",
        fontsize=11,
        color=INK,
    )
    for col, (dx, pair) in enumerate(fields):
        axes[0, col].set_title(f"{dx} m", weight="bold", color=INK, fontsize=12)
        for row, (x, y, speed) in enumerate(pair):
            ax = axes[row, col]
            mesh = ax.pcolormesh(
                (x - 2779824) / 1e3,
                (y - 1192219) / 1e3,
                speed,
                cmap="viridis",
                vmin=0,
                vmax=5,
                shading="flat",
            )
            ax.set(xlim=(-1.5, 1.5), ylim=(-1.5, 1.5), xticks=[], yticks=[], aspect="equal")
            ax.spines[:].set_visible(False)
            line = ax.plot([-0.234, 0.234], [0.135, -0.135], lw=1.6, color="white")[0]
            line.set_path_effects([effects.withStroke(linewidth=3.0, foreground=INK)])
            ax.scatter([0], [0], facecolors="white", edgecolors=INK, s=29, zorder=4)
            if col == 0:
                ax.set_ylabel(["HICAR", "MLWind"][row], weight="bold", color=INK, fontsize=12)
            if row == 0 and col == 0:
                ax.plot([-1.29, -0.29], [-1.27, -1.27], color="white", lw=2)
                ax.text(-1.29, -1.15, "1 km", color="white", weight="bold")
    cb = fig.colorbar(
        mesh, cax=fig.add_axes([0.18, 0.12, 0.64, 0.018]), orientation="horizontal", extend="max"
    )
    cb.set_label("m/s", labelpad=-24, x=1.1)
    cb.outline.set_visible(False)
    fig.text(
        0.047,
        0.038,
        "North up. The white line spans ±270 m at the crest. Scalar speed alone cannot verify flow direction.",
        fontsize=9,
        color=INK,
    )
    fig.savefig(root / f"map-{network}-{'SE' if sign < 0 else 'NW'}.png", dpi=175)
    plt.close(fig)


def profiles(root, spacings):
    d = pd.concat([pd.read_csv(root / f"H{dx}-surface.csv") for dx in spacings])
    d = d[(d["shift"] == 0) & (d.model != "MLWind full")]
    fig, axes = plt.subplots(2, 4, figsize=(13.4, 7.4), sharex=True, sharey="row")
    fig.subplots_adjust(left=0.088, right=0.975, top=0.765, bottom=0.21, hspace=0.25, wspace=0.08)
    fig.text(
        0.061,
        0.914,
        "Does the crest feature survive averaging?",
        color=INK,
        weight="bold",
        fontsize=19,
    )
    fig.text(
        0.061,
        0.856,
        "10 m scalar speed   /   Profiles follow the observed flow   /   MLWind excludes nearby stations",
        color=INK,
        fontsize=11,
    )
    for i, flow in enumerate(["SE", "NW"]):
        for j, ax in enumerate(axes[i]):
            model = ["HICAR", "MLWind withheld"][j // 2]
            support = ["native", "LV95_250m"][j % 2]
            q = d[(d.model == model) & (d.support == support) & (d.flow == flow)]
            assert len(q) == len(spacings)
            ax.axvspan(-45, 45, color="#edf1f2")
            ax.grid(axis="y", color="#dce3e5", lw=0.6)
            for dx in spacings:
                p = q[q.dx == dx][list(map(str, BINS))].values[0]
                ax.plot(BINS, p, color=COLORS[dx], marker="o", ms=3, lw=1.6)
            if not i:
                ax.set_title(
                    model.split()[0] + ("  ·  native" if not j % 2 else "  ·  250 m means"),
                    fontsize=10,
                    weight="bold",
                    color=INK,
                )
            if not j:
                ax.set_ylabel(f"{i + 2} May   ·   {flow}\nSpeed (m/s)", color=INK, labelpad=10)
            ax.set_xticks([-270, 0, 270])
            ax.spines[["right", "top"]].set_visible(False)
            ax.tick_params(length=0, labelsize=9, colors=INK, pad=6)
    fig.text(
        0.53, 0.12, "Distance from crest (m)    ·    Positive downwind", ha="center", color=INK
    )
    fig.legend(
        handles=[
            Line2D([], [], color=COLORS[dx], marker="o", ms=4, label=f"{dx} m") for dx in spacings
        ],
        loc="lower center",
        bbox_to_anchor=(0.52, 0.028),
        ncol=4,
        frameon=False,
    )
    fig.savefig(root / "scalar.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    p.add_argument("cores", nargs="+", type=Path)
    a = p.parse_args()
    events = pd.read_csv(a.dest / "episodes.csv")
    dxs = []
    for core in a.cores:
        with np.load(core) as d:
            dxs.append(int(d["dx"]))
    assert dxs == sorted(set(dxs), reverse=True)
    for network in ["withheld", "full"]:
        for sign in [-1, 1]:
            maps(a.cores, a.dest / "matched", events, network, sign)
    profiles(a.dest / "matched", dxs)
