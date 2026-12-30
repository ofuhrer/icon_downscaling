"""Compare fixed station sampling operators and diagnose the local range of hourly winds."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .daily import sealed
from .dense_score import speed_metrics
from .neighbourhood import CENTRE, INNER, bounds, cells, weights
from .produce import digest
from .score_directions import angle_error

TERRAIN = "97ba3b2e9cb22a2cf6b2e18f4c00dd5ae34c312686adfe4cbb01d8102d137f07"


def match(s, d):
    for k in ["ids", "e", "n", "tpi"]:
        np.testing.assert_array_equal(s[k], d[k])
    ends = s["ending_utc"]
    if not np.all(np.diff(ends) > np.timedelta64(0, "h")):
        raise ValueError("unordered days")
    ix = np.searchsorted(ends, d["ending_utc"])
    np.testing.assert_array_equal(ends[ix], d["ending_utc"])
    if "product_sha" in d:
        np.testing.assert_array_equal(np.unique(s["products"][ix // 24]), [str(d["product_sha"])])
    v = s["wind"][ix]
    for i, k in enumerate(["hybrid", "hybrid_u", "hybrid_v"]):
        np.testing.assert_array_equal(v[:, :, CENTRE, i], d[k])
    return v


def evaluate(d, v, operators):
    y = d["obs"]
    speed, u, w = np.moveaxis(d["measured"], -1, 0)
    vectors = np.isfinite(u + w)
    methods = {k: np.einsum("tncf,nc->tnf", v, q) for k, q in operators.items()}
    direction = vectors & (speed >= 1) & (np.hypot(u, w) > 1e-6)
    for a in methods.values():
        direction &= np.hypot(a[..., 1], a[..., 2]) > 1e-6
    metrics, ranges = [], []
    groups = {"all": np.ones(len(d["ids"]), bool), "high": d["tpi"] > 50, "valley": d["tpi"] < -50}
    for group, mask in groups.items():
        mask = mask & np.isfinite(y).any(0)
        if not mask.any():
            continue
        for name, wind in methods.items():
            pred, east, north = np.moveaxis(wind, -1, 0)
            valid = vectors & mask
            use = direction & mask
            metrics.append(
                dict(
                    group=group,
                    method=name,
                    **speed_metrics(y[:, mask], pred[:, mask]),
                    vector_count=valid.sum(),
                    direction_count=use.sum(),
                    vector_error=np.hypot(east - u, north - w)[valid].mean()
                    if valid.any()
                    else np.nan,
                    direction_mae=angle_error(east[use], north[use], u[use], w[use]).mean()
                    if use.any()
                    else np.nan,
                )
            )
        for label, idx in [("3x3", INNER), ("5x5", slice(None))]:
            ranges.append(
                dict(group=group, window=label, **bounds(y[:, mask], v[:, mask][:, :, idx, 0]))
            )
    return pd.DataFrame(metrics), pd.DataFrame(ranges), methods


def run(grid, sample, paired):
    if digest(grid) != TERRAIN or not paired.with_suffix(".npz.ready").is_file():
        raise ValueError("wrong terrain or open verification sample")
    with np.load(grid) as g, np.load(sealed(sample, "sample")) as s, np.load(paired) as d:
        v = match(s, d)
        j, i = cells(g["x"], g["y"], s["e"], s["n"])
        x, y = g["x"][i], g["y"][j]
        np.testing.assert_array_equal(s["x"], x)
        np.testing.assert_array_equal(s["y"], y)
        tpi = g["TOPO_TPI_2000M"][j, i]
        target = s["tpi"]
        ops = weights(x, y, s["e"], s["n"], tpi, target)
        scores, ranges, methods = evaluate(d, v, ops)
        scores.to_csv("metrics.csv", index=False, mode="x")
        ranges.to_csv("bounds.csv", index=False, mode="x")
        selected = ops["terrain"].argmax(1)
        rows = []
        for k, site in enumerate(s["ids"]):
            use = np.isfinite(d["obs"][:, k])
            if not use.any():
                continue
            truth = d["obs"][use, k]
            a = selected[k]
            dist = np.hypot(x[k, a] - s["e"][k], y[k, a] - s["n"][k])
            row = dict(
                site=site,
                tpi=target[k],
                central=tpi[k, CENTRE],
                matched=tpi[k, a],
                distance=dist,
                obs=truth.mean(),
                **bounds(truth[:, None], v[use, k : k + 1, :, 0]),
            )
            for name, wind in methods.items():
                f = wind[use, k, 0]
                row[name] = f.mean()
                row[name + "_mae"] = abs(f - truth).mean()
            rows.append(row)
        pd.DataFrame(rows).to_csv("sites.csv", mode="x", index=False)
        print(
            "source",
            digest(paired),
            "moved",
            np.sum(selected != CENTRE),
            "max distance",
            max(r["distance"] for r in rows),
        )
        print(
            scores[["group", "method", "mae", "hits", "false", "vector_error", "direction_mae"]]
            .round(4)
            .to_string(index=False)
        )
        print(ranges.to_string(index=False))


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
