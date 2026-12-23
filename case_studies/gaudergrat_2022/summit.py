"""Hourly 10 m comparison at the out-of-training summit site, including direction subsets."""

from pathlib import Path
import argparse

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from crossing_plot import COLORS, INK

HOURS = np.r_[13:22, 33:42]


def assemble(prefixes):
    tables = []
    for name in prefixes:
        d = pd.read_csv(name + "-mast.csv")
        d = d[d.hour.isin(HOURS) & d.station.eq("WFJ")].copy().sort_values("hour")
        np.testing.assert_array_equal(d.hour, HOURS)
        assert d.mast_m.eq(10).all() and not d.train.any() and d.interior.all()
        assert np.isfinite(d[["obs", "hicar", "ml_withheld", "ml_full"]]).all().all()
        if tables:
            np.testing.assert_allclose(tables[0].obs, d.obs)
        d["dx"] = int(Path(name).name[1:])
        tables.append(d)
    return pd.concat(tables, ignore_index=True)


def score(df, events):
    groups = {"both": HOURS, "2 May": HOURS[:9], "3 May": HOURS[9:]}
    for sign, flow in [(-1, "SE"), (1, "NW")]:
        for shift in [0, -1]:
            groups[flow + " shift " + str(shift)] = (
                np.unique(events.loc[events.sign == sign, "hour"]) + shift
            )
    out = []
    for key, hours in groups.items():
        q = df[df.hour.isin(hours)]
        for dx, b in q.groupby("dx"):
            assert len(b) == len(hours) and len(b) > 1
            for k in ["hicar", "ml_withheld", "ml_full"]:
                err = b[k] - b.obs
                loo = (err.abs().sum() - err.abs()) / (len(err) - 1)
                out.append(
                    dict(
                        period=key,
                        dx=dx,
                        model=k,
                        hours=len(b),
                        observed=b.obs.mean(),
                        predicted=b[k].mean(),
                        bias=err.mean(),
                        mae=err.abs().mean(),
                        rmse=np.sqrt((err**2).mean()),
                        omit_min=loo.min(),
                        omit_max=loo.max(),
                        better_than_withheld=(err.abs() < (b.ml_withheld - b.obs).abs()).sum()
                        if k == "hicar"
                        else None,
                        distance=b.distance.iloc[0] if k == "hicar" else None,
                        dz=b.dz.iloc[0] if k == "hicar" else None,
                    )
                )
    return pd.DataFrame(out)


def draw(df, root):
    fig, axs = plt.subplots(2, 2, figsize=(11.2, 7.3), sharey=True, sharex="col")
    fig.subplots_adjust(left=0.078, bottom=0.209, top=0.80, right=0.955, hspace=0.23, wspace=0.08)
    fig.text(
        0.075,
        0.91,
        "Weissfluhjoch summit   /   Hourly wind speed",
        color=INK,
        fontsize=18,
        weight="bold",
    )
    fig.text(
        0.075,
        0.85,
        "WFJ   ·   10 m instrument   ·   18 matched hours   ·   Nearby stations excluded from MLWind conditioning",
        color=INK,
        fontsize=10.7,
    )
    for j, (day, hours) in enumerate([(2, HOURS[:9]), (3, HOURS[9:])]):
        axs[0, j].set_title(f"{day} May 2022", weight="bold", loc="left", color=INK)
        for i, (src, title) in enumerate([("hicar", "HICAR"), ("ml_withheld", "MLWind")]):
            ax = axs[i, j]
            for n, (dx, q) in enumerate(df[df.hour.isin(hours)].groupby("dx", sort=False)):
                x = q.hour % 24
                if n == 0:
                    ax.plot(x, q.obs, "o-", color=INK, lw=2.3, ms=4, label="Observed", zorder=5)
                ax.plot(x, q[src], ".-", color=COLORS[dx], lw=1.75, label=f"{dx} m")
            ax.set(xticks=hours % 24, ylim=(0, None))
            ax.spines[["top", "right"]].set_visible(False)
            ax.grid(axis="y", alpha=0.2)
            if j == 0:
                ax.set_ylabel(title + " (m/s)")
            if i == 1:
                ax.set_xlabel("Ending hour (UTC)")
    fig.legend(
        *axs[0, 0].get_legend_handles_labels(),
        loc="lower center",
        ncol=5,
        bbox_to_anchor=(0.5, 0.078),
        frameon=False,
    )
    fig.text(
        0.075,
        0.041,
        "WFJ is absent from the MLWind training sites. The dates occur in training. REA-L assimilation of WFJ has not been established.",
        color=INK,
        fontsize=9,
    )
    fig.savefig(root / "summit.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("events", type=Path)
    p.add_argument("root", type=Path)
    p.add_argument("prefixes", nargs="+")
    a = p.parse_args()
    df = assemble(a.prefixes)
    df.to_csv(a.root / "summit_hours.csv", index=False, float_format="%.5f")
    score(df, pd.read_csv(a.events)).to_csv(
        a.root / "summit_scores.csv", index=False, float_format="%.6f"
    )
    draw(df, a.root)
