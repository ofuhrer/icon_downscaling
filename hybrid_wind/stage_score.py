"""Describe threshold crossings through the diagnostic analysis. No counterfactual reruns."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .daily import sealed
from .dense_score import speed_metrics
from .score_directions import angle_error


def crossings(y, before, after):
    if before.shape != y.shape or after.shape != y.shape or not np.isfinite(before + after).all():
        raise ValueError("invalid stages")
    valid = np.isfinite(y)
    event = valid & (y > 8)
    left, right = before > 8, after > 8
    return dict(
        hits_lost=(event & left & ~right).sum(),
        hits_added=(event & ~left & right).sum(),
        false_removed=(valid & ~event & left & ~right).sum(),
        false_added=(valid & ~event & ~left & right).sum(),
    )


def align(s, d):
    for key in ["ids", "e", "n"]:
        np.testing.assert_array_equal(s[key], d[key])
    ends = s["ending_utc"]
    if not np.all(np.diff(ends) > np.timedelta64(0, "h")):
        raise ValueError("expected ordered non-overlapping trace")
    ix = np.searchsorted(ends, d["ending_utc"])
    np.testing.assert_array_equal(ends[ix], d["ending_utc"])
    np.testing.assert_array_equal(s["gp"][ix], d["gp"])
    if "product_sha" in d:
        np.testing.assert_array_equal(np.unique(s["products"][ix // 24]), [str(d["product_sha"])])
    result = {k: s[k][ix] for k in ["initial", "adjusted", "projected"]}
    for i, k in enumerate(["hybrid", "hybrid_u", "hybrid_v"]):
        np.testing.assert_array_equal(result["projected"][:, :, i], d[k])
    return result


def run(folder, paired):
    with np.load(sealed(folder, "sample")) as s, np.load(paired) as d:
        wind = align(s, d)
        y = d["obs"]
        speed, u, v = np.moveaxis(d["measured"], -1, 0)
        good = np.isfinite(u + v)
        direct = good & (speed >= 1) & (np.hypot(u, v) > 1e-6)
        for a in wind.values():
            direct &= np.hypot(a[..., 1], a[..., 2]) > 1e-6
        rows = []
        for group, test in [
            ("all", np.ones(len(d["ids"]), bool)),
            ("high", d["tpi"] > 50),
            ("valley", d["tpi"] < -50),
        ]:
            use = test & np.isfinite(y).any(0)
            if not use.any():
                continue
            prev = None
            for name, values in wind.items():
                a, x, z = np.moveaxis(values, -1, 0)
                vector = good & use
                angle = direct & use
                events = use & np.isfinite(y) & (y > 8)
                change = crossings(y[:, use], prev[:, use], a[:, use]) if prev is not None else {}
                rows.append(
                    dict(
                        group=group,
                        stage=name,
                        **speed_metrics(y[:, use], a[:, use]),
                        vector_error=np.hypot(x - u, z - v)[vector].mean()
                        if vector.any()
                        else np.nan,
                        degrees=angle_error(x[angle], z[angle], u[angle], v[angle]).mean()
                        if angle.any()
                        else np.nan,
                        observed_strong=y[events].mean() if events.any() else np.nan,
                        predicted_strong=a[events].mean() if events.any() else np.nan,
                        **change,
                    )
                )
                prev = a
        table = pd.DataFrame(rows)
        table.to_csv("steps.csv", mode="x", index=False)
        print(table.drop(columns=["csi", "mean_error", "bias"]).round(3).to_string(index=False))


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
