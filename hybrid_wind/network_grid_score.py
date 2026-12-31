"""Check paired station and interior field changes from reducing simultaneous reports."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional_grid import CASES, hours
from .conditional_grid_score import reference
from .daily import sealed
from .dense_score import speed_metrics
from .network_grid import GROUPS, MASK, METRICS, intersect
from .produce import digest
from .retain_holdout import HICAR

REV = "0ca3ede3a38243818d9f779e361f8a52f4cccda5"


def check_pilot(sample, pilot):
    if set(sample) != set(pilot):
        raise ValueError("different sample contents")
    for k, x in sample.items():
        take = x[1:2] if x.ndim and x.shape[0] == 24 else x
        if k not in ("mean_abs_quantiles", "mean_over01"):
            np.testing.assert_array_equal(take, pilot[k], err_msg=k)


def read(h, folder, day, mode):
    src = (folder / "sources").read_text().splitlines()
    if src != [REV, HICAR, day, mode]:
        raise ValueError("wrong replay source")
    sample = sealed(folder, "sample")
    with np.load(sample) as f:
        a = dict(f)
    ix = hours(mode)
    d = reference(h, day)
    if a["revision"] != REV or a["control"] != CASES[day][3] or a["mask"] != MASK:
        raise ValueError("changed solver, control or mask")
    for k, name in [
        ("ending_utc", "ending_utc"),
        ("speed", "hybrid"),
        ("u", "hybrid_u"),
        ("v", "hybrid_v"),
        ("gp", "gp"),
        ("full_counts", "context_count"),
    ]:
        np.testing.assert_array_equal(a[k], d[name][ix])
    np.testing.assert_array_equal(a["ids"], d["ids"])
    mask = h / "network20-ba07284/archive-mask.npz"
    station = h / "calendar-0494f83/months" / (day[:7] + ".npz")
    if digest(mask) != MASK or digest(station) != a["station"] or d["station_sha"] != a["station"]:
        raise ValueError("wrong station dates")
    with np.load(mask) as m, np.load(station) as s:
        np.testing.assert_array_equal(a["counts"], intersect(m, s, a["ending_utc"])[1])
    if a["totals"].shape != (len(ix), len(GROUPS), len(METRICS)) or not (
        np.isfinite(a["totals"]).all()
        and (a["totals"][:, 0, 0] == 1372000).all()
        and ((a["residual"] >= 0) & (a["residual"] <= 1e-8)).all()
    ):
        raise ValueError("bad field count or projection")
    print(
        day,
        mode,
        digest(sample),
        "reports",
        a["counts"].min(),
        a["counts"].max(),
        "closure",
        a["residual"].max(),
    )
    return a, d, ix


def score(h, pilot, day, full=None):
    a, d, ix = read(h, pilot, day, "pilot")
    if full is not None:
        b, d, ix = read(h, full, day, "day")
        check_pilot(b, a)
        print("exact second hour")
        a = b
    totals = pd.DataFrame(a["totals"].sum(0), index=GROUPS, columns=METRICS)
    metrics = totals.iloc[:, 1:].div(totals.n, axis=0)
    print(metrics.round(5).to_string())
    print(
        "abs change of mean p50 p95 p99 max, fraction >0.1",
        a["mean_abs_quantiles"],
        a["mean_over01"],
    )
    metrics.to_csv("field.csv", mode="x")
    y = d["obs"][ix]
    _, u, v = np.moveaxis(d["measured"][ix], -1, 0)
    rows = []
    for group, use in [
        ("all", np.ones(48, bool)),
        ("high", d["tpi"] > 50),
        ("valley", d["tpi"] < -50),
    ]:
        sites = use & np.isfinite(y).any(0)
        vec = np.isfinite(u + v) & use
        if not sites.any():
            continue
        for tag in ("", "sparse_"):
            err = np.hypot(u - a[tag + "u"], v - a[tag + "v"])
            rows.append(
                dict(
                    group=group,
                    network=tag.rstrip("_") or "full",
                    vector_mae=err[vec].mean() if vec.any() else np.nan,
                    vectors=vec.sum(),
                    **speed_metrics(y[:, sites], a[tag + "speed"][:, sites]),
                )
            )
    out = pd.DataFrame(rows)
    out.to_csv("stations.csv", mode="x", index=False)
    print(out.round(4).to_string(index=False))


if __name__ == "__main__":
    score(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], *map(Path, sys.argv[4:]))
