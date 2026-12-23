"""Extent sensitivity in the common interior. All panels use the same 109 times."""

import sys
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt


def draw(root, paths):
    data = {}
    for path in paths:
        with np.load(path) as f:
            axis = f["axis8"] / 1000
            assert np.allclose(axis, np.linspace(-4, 4, 41))
            sel = (f["time"] >= 43200) & (f["time"] <= 75600)
            np.testing.assert_array_equal(f["time"][sel], np.arange(43200, 75601, 300))
            data[int(f["extent"])] = np.hypot(f["u10"][sel], f["v10"][sel])
    assert set(data) == {32, 48, 64}
    ink = "#142e38"
    fig, axs = plt.subplots(1, 3, figsize=(12.9, 5.55))
    fig.subplots_adjust(left=0.069, right=0.918, bottom=0.21, top=0.769, wspace=0.22)
    fig.text(
        0.066,
        0.91,
        "Does a larger domain change the local winds?",
        fontsize=19,
        weight="bold",
        color=ink,
    )
    fig.text(
        0.066,
        0.85,
        "Gaudergrat   /   2 May 2022   ·   12–21 UTC   ·   200 m mesh   ·   Mean absolute difference in 10 m speed",
        fontsize=11,
        color=ink,
    )
    for ax, (i, j) in zip(axs, [(32, 48), (32, 64), (48, 64)]):
        s = abs(data[i] - data[j]).mean(axis=0)
        im = ax.imshow(
            s,
            extent=(-4.1, 4.1, -4.1, 4.1),
            origin="lower",
            cmap="magma",
            vmin=0,
            vmax=0.05,
            interpolation="nearest",
        )
        ax.set(xticks=[-4, -2, 0, 2, 4], yticks=[-4, -2, 0, 2, 4])
        ax.set_title(
            f"{i} vs {j} km   /   mean {s.mean():.3f} m/s",
            loc="left",
            fontsize=10.5,
            weight="bold",
            color=ink,
        )
        ax.add_patch(plt.Rectangle((-1, -1), 2, 2, edgecolor="white", fill=False, lw=1))
        ax.scatter(0, 0, marker="^", s=38, c="white", edgecolor=ink, lw=0.6)
    axs[0].set_ylabel("North of crest (km)")
    axs[1].set_xlabel("East of crest (km)")
    fig.colorbar(im, cax=fig.add_axes([0.94, 0.225, 0.012, 0.53]), label="m/s", extend="max")
    fig.text(
        0.066,
        0.072,
        "Triangle   /   crest       White square   /   central 2 km       Each cell averages 109 simultaneous five-minute snapshots.",
        color=ink,
        fontsize=9,
    )
    fig.savefig(root / "difference.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    draw(Path(sys.argv[1]), sys.argv[2:])
