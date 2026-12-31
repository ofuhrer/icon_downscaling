"""Compare projected 2019 days with archived 10 m winds, limits and held-out observations."""

from datetime import datetime
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional_grid import hours
from .conditional_grid_score import paired_daily, surface_controls
from .corridor_check import assess
from .corridor_compare import paired_points
from .corridor_grid import STATIC, TREES
from .corridor_national_score import compare_bounds
from .corridor_patch import VARIANTS
from .corridor_transfer import SELECTION
from .corridor_transfer_score import PAIRS
from .corridor_window import STORM, CONTROL
from .daily import sealed
from .dense_score import speed_metrics
from .holdout import MODEL
from .interval_transfer import evaluate
from .joint import calibration
from .produce import digest
from .retain_holdout import HICAR
from .year_samples import key, manifest

REV = "4d65534a3db0d79943f085c479832d74ea8bdb19"
STORM_PAIRS = "dc563ff019089b46cb4ac3238b44d3e64f1f93fafb15a58d48a0b5899e949fb1"
BOUNDS = {
    STORM: "66051ed2a13c1eea50d28e044d93b6626f40c662c162f68d2414eb2f57d85244",
    "2019-01-08": "e2df195b6c0eeb0b1da703120787162bd053afff5cd5fe90db6d08c81892853b",
    "2019-07-07": "d54d4b95ced2455b19c022485cf455e6b7deb1d216590fe85b04e25c9e983a2f",
}


def reference(h, day):
    date = datetime.fromisoformat(day)
    job, rev, expected = (
        (6035782, "d87bc69", STORM_PAIRS) if day == STORM else (6035650, "4fca3cc", PAIRS)
    )
    root = h / f"readback-{job}"
    path = h / f"series-{job}-{rev}" / "paired.npz"
    file = root / "selection.json"
    bounds = sealed(root / "bounds" / key(date), "bounds")
    if (
        digest(path) != expected
        or digest(bounds) != BOUNDS[day]
        or (day != STORM and digest(file) != SELECTION)
    ):
        raise ValueError("unexpected selection")
    pair = manifest(file)[key(date)]
    if day == STORM and tuple(pair) != CONTROL:
        raise ValueError("unverified private storm")
    with np.load(path) as src, np.load(bounds) as lim:
        if [lim["sample"], lim["wind"]] != pair:
            raise ValueError("wrong limits")
        times = np.datetime64(day, "h") + np.arange(1, 25)
        ix = np.searchsorted(src["ending_utc"], times)
        np.testing.assert_array_equal(src["ending_utc"][ix], times)
        np.testing.assert_array_equal(lim["ending_utc"], times)
        np.testing.assert_array_equal(lim["ids"], src["ids"])
        d = {k: src[k] for k in ("ids", "tpi", "e", "n", "ground_all")}
        d.update(
            {
                k: src[k][ix]
                for k in (
                    "obs",
                    "measured",
                    "rea",
                    "rea_u",
                    "rea_v",
                    "blend",
                    "mlwind",
                    "point_blend",
                    "hybrid",
                    "hybrid_u",
                    "hybrid_v",
                    "ending_utc",
                )
            }
        )
        return d, lim["bounds"], pair[1]


def read(h, folder):
    rev, hicar, day, mode = (folder / "sources").read_text().splitlines()
    if rev != REV or hicar != HICAR or day not in BOUNDS:
        raise ValueError("invalid replay identifiers")
    ix = hours(mode)
    d, old, wind = reference(h, day)
    path = sealed(folder, "sample")
    with np.load(path) as a, np.load(sealed(folder, "evidence")) as b:
        s, e = dict(a), dict(b)
    recipe = json.loads(str(e["recipe"]))
    source = recipe["source"]
    if (
        s["control_sha"] != wind
        or s["table_sha"] != TREES
        or s["revision"] != rev
        or s["update"] != "bounded_trial"
        or s["weather"] != "all"
        or s["product_sha"] != e["wind"]
        or e["sample"] != digest(path)
        or recipe["revision"] != rev
        or recipe["weather"] != "all"
        or recipe["trees"] != TREES
        or source[2:4] != [MODEL, STATIC]
        or source[6:] != ["observed", "joint-v1", *calibration(datetime.fromisoformat(day))]
        or len(e["hashes"]) != len(ix)
    ):
        raise ValueError("unverified trial or intervals")
    np.testing.assert_array_equal(s["ids"], d["ids"])
    for k, ref in (
        ("raw", "rea"),
        ("ending_utc", "ending_utc"),
        ("control_speed", "hybrid"),
        ("control_u", "hybrid_u"),
        ("control_v", "hybrid_v"),
    ):
        np.testing.assert_array_equal(s[k], d[ref][ix])
    compare_bounds(e, s["trial_speed"])
    if day != STORM:
        source = sealed(h / "corridor-6036068", "transfer")
        if digest(source) != "b61a485a95feb1f3b86725080bde90e5f6996ea48ec8ead52945fe85e1eced34":
            raise ValueError("unverified 47-day target replay")
        with np.load(source) as ref:
            np.testing.assert_array_equal(s["ids"], ref["ids"])
            rows = np.searchsorted(ref["ending_utc"], s["ending_utc"])
            np.testing.assert_array_equal(ref["ending_utc"][rows], s["ending_utc"])
            np.testing.assert_allclose(
                np.stack([s["speed"], s["conditional"]], 1),
                ref["speed"][rows, VARIANTS.index("all")],
                atol=2e-5,
                rtol=0,
            )
    return day, ix, d, s, e, old[:, ix]


def run(h, folder):
    day, ix, d, s, e, old = read(h, folder)
    pred = surface_controls(d, s, ix)
    obs = d["obs"][ix]
    measured = d["measured"][ix]
    _, u, v = np.moveaxis(measured, -1, 0)
    pts = {k: d[k][ix] for k in ("mlwind", "point_blend")}
    pts["gp"] = s["speed"]
    pairs = paired_daily(d, obs, u, v, np.isfinite(u + v), pred)
    extra = paired_points(dict(d, obs=obs), pred["trial"][0], pts)
    pd.concat([pairs, extra]).to_csv("pairs.csv", index=False, mode="x")
    fields = {k: np.stack(arr, -1) for k, arr in pred.items()}
    fields.update(pts)
    pd.DataFrame(assess(day, "projected", obs, measured, d["tpi"], fields)).to_csv(
        "scores.csv", index=False, mode="x"
    )
    rows = []
    sites = []
    for name, bounds in (("control", old), ("trial", e["bounds"])):
        speed = pred[name][0]
        lo, hi = bounds
        if np.any((lo > speed) | (hi < speed)):
            raise ValueError("wind outside envelope")
        for group, sel in (
            ("all", True),
            ("ground", d["ground_all"]),
            ("high", d["tpi"] > 50),
            ("valley", d["tpi"] < -50),
            ("strong", obs > 8),
            ("strong_valley", (d["tpi"] < -50) & (obs > 8)),
        ):
            keep = np.isfinite(obs) & sel
            if keep.any():
                rows.append(
                    dict(group=group, method=name, **evaluate(obs[keep], lo[keep], hi[keep]))
                )
        for j, site in enumerate(s["ids"]):
            keep = np.isfinite(obs[:, j])
            if keep.any():
                sites.append(
                    dict(
                        site=site,
                        method=name,
                        tpi=d["tpi"][j],
                        ground=d["ground_all"][j],
                        **speed_metrics(obs[:, [j]], speed[:, [j]]),
                        **evaluate(obs[keep, j], lo[keep, j], hi[keep, j]),
                    )
                )
    pd.DataFrame(rows).to_csv("bounds.csv", mode="x", index=False)
    pd.DataFrame(sites).to_csv("sites.csv", mode="x", index=False)
    print(day, len(ix), s["peak"].max(), s["residual"].max())


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
