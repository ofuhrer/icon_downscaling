"""Direction of the wind entering HICAR and the resulting beam estimates."""

import sys
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from crossing_plot import INK


def plot(root, dx):
    profiles = pd.read_csv(root / "profiles.csv", parse_dates=["event"])
    q = profiles[(profiles.test == "primary") & (profiles["shift"] == 0) & profiles.offset_m.eq(0)]
    table = []
    fig, axs = plt.subplots(
        2, 2, figsize=(12.4, 7.7), sharex="col", sharey=True, gridspec_kw={"width_ratios": [1.8, 1]}
    )
    fig.subplots_adjust(left=0.076, right=0.963, bottom=0.235, top=0.784, hspace=0.31, wspace=0.091)
    fig.text(
        0.073,
        0.91,
        "Does the incoming wind have the observed direction?",
        weight="bold",
        fontsize=18,
        color=INK,
    )
    fig.text(
        0.074,
        0.856,
        f"{dx} m grid   /   Actual REA-L forcing after hicarprep and the resulting HICAR winds   ·   Archive clock as UTC",
        fontsize=11,
        color=INK,
    )
    fig.text(
        0.074,
        0.816,
        "Positive values follow the upper lidar flow. Points below zero indicate the opposite sign.",
        color=INK,
    )
    for j, (flow, day) in enumerate([("SE", 2), ("NW", 3)]):
        for i, (mode, title) in enumerate([("reference", "Upper reference"), ("RHE", "Crest")]):
            ax = axs[i, j]
            b = q[(q.flow == flow) & (q["mode"] == mode)].sort_values("event")
            x = np.arange(len(b))
            ax.axhspan(-2.7, 0, color="#f9efeb", alpha=0.90)
            ax.axhline(0, color="#9a7869", lw=1)
            for col, label, color, marker, offset in [
                ("obs", "Lidar", INK, "o", -0.17),
                ("input" + str(dx), "Prepared REA-L", "#007a74", "s", 0.0),
                ("H" + str(dx), "HICAR", "#c05417", "^", 0.17),
            ]:
                ax.scatter(x + offset, b[col], label=label, c=color, marker=marker, s=36, zorder=4)
                table.append(
                    dict(
                        flow=flow,
                        level=mode,
                        source=label,
                        n=len(b),
                        same_sign=(np.sign(b[col]) == np.sign(b.obs)).sum(),
                        median=b[col].median(),
                        mae=abs(b[col] - b.obs).mean(),
                    )
                )
            ax.set_title(
                f"{day} May toward {flow}   /   {title}",
                loc="left",
                color=INK,
                weight="bold",
                fontsize=11,
            )
            ax.set_xticks(x, b.event.dt.strftime("%H:%M"), rotation=40, ha="right", fontsize=8)
            ax.set_xlim(-0.6, len(b) - 0.4)
            if j == 0:
                ax.set_ylabel("Radial velocity (m/s)")
            ax.grid(axis="y", alpha=0.2)
            ax.spines[["top", "right"]].set_visible(False)
    fig.legend(
        *axs[0, 0].get_legend_handles_labels(),
        loc="lower center",
        ncol=3,
        frameon=False,
        bbox_to_anchor=(0.51, 0.083),
    )
    fig.text(
        0.074,
        0.064,
        "Labels use horizontal scan times. The upper reference is from the preceding vertical scan, roughly four minutes earlier. All points use their own scan time.",
        fontsize=8.7,
        color=INK,
    )
    fig.text(
        0.074,
        0.032,
        "Reynolds et al. (2024), EnviDat 481. Forcing is hourly and terrain-adjusted. HICAR output is sampled every five minutes.",
        fontsize=8.7,
        color=INK,
    )
    fig.savefig(root / "direction.png", dpi=150)
    plt.close(fig)
    pd.DataFrame(table).to_csv(root / "direction.csv", index=False, float_format="%.6f")


if __name__ == "__main__":
    plot(Path(sys.argv[1]), int(sys.argv[2]))
