"""Paired lower-beam sensitivity, retaining only complete observed crossings."""

from itertools import combinations
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from gates import BINS


def contrast(q, a, b):
    # Pair before reducing. Each scan contributes one value per bin.
    diff = q.pivot(index="event", columns="offset_m", values=a) - q.pivot(
        index="event", columns="offset_m", values=b
    )
    diff = diff.reindex(columns=BINS).dropna()
    if diff.empty:
        return {}
    hours = pd.to_datetime(diff.index).ceil("h")
    deficit = diff[0] - diff[270]
    omitted = [deficit[hours != h].mean() for h in hours.unique()]
    return dict(
        first=a,
        second=b,
        scans=len(diff),
        hours=hours.nunique(),
        mae=diff.abs().to_numpy().mean(),
        maximum=diff.abs().to_numpy().max(),
        crest=diff[0].mean(),
        rise=(diff[0] - diff[-270]).mean(),
        deficit=deficit.mean(),
        lower_deficits=(deficit < 0).sum(),
        omit_hour_min=min(omitted),
        omit_hour_max=max(omitted),
    )


def summarize(frame):
    cols = frame.columns[frame.columns.get_loc("obs") + 1 :].to_list()
    rows = []
    for (flow, shift), q in frame[(frame["mode"] == "RHE") & (frame.test == "primary")].groupby(
        ["flow", "shift"]
    ):
        for a, b in combinations([*cols, "obs"], 2):
            row = contrast(q, a, b)
            if row:
                rows.append(dict(flow=flow, shift=shift, **row))
    return pd.DataFrame(rows)


def sectors(frame):
    # Within-scan spatial variability, not an instrument error estimate.
    good = frame[(frame.n >= 4) & frame.subset.isin(["south", "north"])]
    s = good.pivot(index=["event", "offset_m"], columns="subset", values="obs").dropna()
    s["absolute_difference"] = np.abs(s.north - s.south)
    return s.reset_index()


if __name__ == "__main__":
    root = Path(sys.argv[1])
    summarize(pd.read_csv(root / "profiles.csv")).to_csv(
        root / "contrasts.csv", index=False, float_format="%.6f"
    )
    if (root / "quality.csv").exists():
        sectors(pd.read_csv(root / "quality.csv")).to_csv(
            root / "sectors.csv", index=False, float_format="%.6f"
        )
