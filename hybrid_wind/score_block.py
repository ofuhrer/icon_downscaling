"""Evaluate an aligned 2020 cross-site block and a matched diagnostic control."""

from datetime import datetime
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np
import pandas as pd

from .audit import inspect
from .operational import locate
from .produce import START, HOUR, digest
from .score_pair import spatial_difference


def aligned_fields(product, control, withheld, ml, sy, sx):
    p, identity = inspect(product)
    d, control_identity = inspect(control)
    hour = int(ml["hour"])
    if (
        identity != control_identity
        or p["kind"] != "withheld_mlwind"
        or d["kind"] != "diagnostic_only"
        or p.get("withheld_sha256") != digest(withheld)
        or p["inputs"][:3] + p["inputs"][4:] != d["inputs"]
        or p["context_count"] != [int(ml["context_count"])]
    ):
        raise ValueError("unmatched analysis or control")
    result = {}
    for name, path, sig in [("hybrid", product, p), ("diagnostic", control, d)]:
        if sig["first_hour"] != (datetime(2020, 1, 1) - START) // HOUR + hour or sig["hours"] != 1:
            raise ValueError("wrong interval")
        with nc.Dataset(path) as f:
            for k in ("x", "y"):
                np.testing.assert_array_equal(f[k][:], ml[k])
            support = np.asarray(f["station_support"][:])
            if not (support[sy, sx] == (name == "hybrid")).all():
                raise ValueError("sites in unsupported area")
            for key in ("speed", "u", "v"):
                field = f[key][0]
                if np.ma.is_masked(field) or not np.isfinite(field).all():
                    raise ValueError(key)
                result[name if key == "speed" else name + "_" + key] = np.asarray(field)[sy, sx]
    return result


def score(source, withheld, product, control):
    ml = np.load(withheld)
    a = np.load(source / "annual-target.npz")
    g = np.load(source / "grid.npz")
    c = np.load(source / "annual-context.npz")
    post = np.load(source / "annual-prod.npz")
    h = int(ml["hour"])
    i = h - 1
    for ids in (g["sites"], post["ids"], ml["excluded"], c["ids"]):
        np.testing.assert_array_equal(a["ids"], ids)
    np.testing.assert_array_equal(c["context"], ml["context"])
    if (
        set(ml["excluded"]) & set(c["context"])
        or not 1 <= h <= 8784
        or any(f["t"][i] != h for f in (a, c, post))
        or np.isfinite(c["y"][i]).sum() != ml["context_count"]
    ):
        raise ValueError("inconsistent holdout")
    swiss = (a["smn"] | a["spn"]).astype(bool)
    m = swiss & np.isfinite(a["obs"][i])
    e, n = g["sx"][m], g["sy"][m]
    sx, _ = locate(ml["x"], e)
    sy, _ = locate(ml["y"], n)
    if np.hypot(e - ml["x"][sx], n - ml["y"][sy]).max() > 177:
        raise ValueError("station beyond target")
    out = aligned_fields(product, control, withheld, ml, sy, sx)
    obs = a["obs"][i, m]
    gp = post["pred"][i, m]
    raw = a["rea"][i, m]
    grid = ml["speed"][sy, sx]
    tpi = c["TOPO_TPI_2000M"][0, -len(m) :][m]
    methods = dict(
        rea=raw,
        hicar=np.load(source / "annualH.npz")["station"][i, 0, m],
        station_gp=gp,
        cheap=0.75 * gp + 0.25 * raw,
        native_gp=grid,
        native_cheap=0.75 * grid + 0.25 * raw,
        diagnostic=out["diagnostic"],
        blend=0.75 * grid + 0.25 * out["diagnostic"],
        hybrid=out["hybrid"],
    )
    frame = pd.DataFrame(dict(site=a["ids"][m], tpi=tpi, obs=obs, **methods))
    for k, v in out.items():
        if k not in methods:
            frame[k] = v
    stats = []
    sens = []
    for name, pred in methods.items():
        if not np.isfinite(pred).all() or pred.min() < 0:
            raise ValueError(name)
        if name != "hybrid":
            sens.append(dict(reference=name, **spatial_difference(e, n, obs, out["hybrid"], pred)))
        for group, mask in [
            ("all", np.ones(len(e), bool)),
            ("TPI>50", tpi > 50),
            ("TPI<-50", tpi < -50),
            ("obs>8", obs > 8),
        ]:
            if not mask.any():
                continue
            err = pred[mask] - obs[mask]
            hit = (pred[mask] > 8) & (obs[mask] > 8)
            union = (pred[mask] > 8) | (obs[mask] > 8)
            stats.append(
                dict(
                    method=name,
                    group=group,
                    sites=len(err),
                    mae=abs(err).mean(),
                    bias=err.mean(),
                    rmse=np.sqrt(np.mean(err**2)),
                    hits=hit.sum(),
                    union=union.sum(),
                    csi=hit.sum() / union.sum() if union.any() else np.nan,
                )
            )
    stats = pd.DataFrame(stats)
    print(
        "hour", h, "stations", len(e), "missing", swiss.sum() - len(e), "above 8", (obs > 8).sum()
    )
    print(stats.pivot(index="method", columns="group", values="mae").round(3))
    print(stats[stats.group == "all"][["method", "bias", "rmse", "hits", "union", "csi"]].round(3))
    frame.to_csv("stations.csv", index=False, mode="x")
    stats.to_csv("metrics.csv", index=False, mode="x")
    pd.DataFrame(sens).to_csv("sensitivity.csv", index=False, mode="x")


if __name__ == "__main__":
    score(*(Path(s) for s in sys.argv[1:]))
