"""Independent station and envelope checks for private full GP interpolation replays."""

from datetime import datetime
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional_grid import CASES, hours
from .conditional_grid_score import paired_daily, reference, surface_controls
from .corridor_check import assess
from .corridor_compare import AUDITS, expanded, paired_points, verify
from .corridor_domain import LINEAR_JOBS, LINEAR_REV
from .corridor_grid import STATIC, TREES
from .corridor_patch import CHECKS, VARIANTS
from .daily import sealed
from .envelope import STEP, envelope
from .holdout import MODEL
from .interval_transfer import evaluate
from .joint import calibration
from .produce import digest
from .retain_holdout import HICAR

REV = "b78d8948dc8be13c642e25122bec68b083ba671e"


def compare_bounds(e, mid):
    ideal = np.stack(
        envelope(*(e[k].astype(float) for k in ("lower", "upper", "conditional")), mid)
    )
    if e["bounds"].shape != ideal.shape:
        raise ValueError("misaligned speed intervals")
    delta = (e["bounds"] - ideal) * np.array([-1.0, 1.0])[:, None, None]
    if not np.isfinite(delta).all() or delta.min() < -1e-10 or delta.max() > STEP + 1e-10:
        raise ValueError("invalid rounded interval")
    return ideal


def read(h, folder):
    rev, hicar, day, mode = (folder / "sources").read_text().splitlines()
    if (rev, hicar) != (REV, HICAR) or day not in CASES:
        raise ValueError("wrong national replay")
    ix = hours(mode)
    d = reference(h, day)
    patch = h / "corridor-6036027" / (day + ".npz")
    path = sealed(folder, "sample")
    with np.load(path) as f, np.load(sealed(folder, "evidence")) as b:
        s, e = dict(f), dict(b)
    recipe = json.loads(str(e["recipe"]))
    if (
        digest(patch) != CHECKS[day]
        or e["sample"] != digest(path)
        or e["wind"] != s["product_sha"]
        or s["revision"] != rev
        or s["control_sha"] != CASES[day][3]
        or s["weather"] != "all"
        or s["table_sha"] != TREES
        or s["update"] != "bounded_trial"
        or len(e["hashes"]) != len(ix)
        or recipe["weather"] != "all"
        or recipe["trees"] != TREES
        or recipe["revision"] != rev
        or recipe["source"][2:4] != [MODEL, STATIC]
        or recipe["source"][6:8] != ["observed", "joint-v1"]
        or recipe["source"][-2:] != list(calibration(datetime.fromisoformat(day)))
    ):
        raise ValueError("unbound wind or speed limits")
    with np.load(patch) as p:
        np.testing.assert_array_equal(p["ids"], s["ids"])
        np.testing.assert_array_equal(p["variants"], VARIANTS)
        np.testing.assert_array_equal(s["ending_utc"], p["ending_utc"][ix])
        np.testing.assert_allclose(
            np.stack([s["speed"], s["conditional"]], axis=1),
            p["speed"][ix, VARIANTS.index("all")],
            atol=2e-5,
            rtol=0,
        )
    np.testing.assert_array_equal(s["ids"], d["ids"])
    for k, old in (
        ("ending_utc", "ending_utc"),
        ("raw", "rea"),
        ("control_speed", "hybrid"),
        ("control_u", "hybrid_u"),
        ("control_v", "hybrid_v"),
    ):
        np.testing.assert_array_equal(s[k], d[old][ix])
    return day, ix, d, s, e


def run(h, folder):
    day, ix, d, s, e = read(h, folder)
    linear, _ = verify(
        h, day, h / "corridor-6035953", AUDITS[day][1], LINEAR_JOBS[day], LINEAR_REV, d
    )
    pred = surface_controls(d, s, ix)
    pred["trees_only"] = tuple(linear["trial_" + k][ix] for k in ("speed", "u", "v"))
    if "hicar" in d:
        pred["hicar"] = tuple(d[k][ix] for k in ("hicar", "hicar_u", "hicar_v"))
    obs = d["obs"][ix]
    measured = d["measured"][ix]
    _, u, v = np.moveaxis(measured, -1, 0)
    pts = {k: d[k][ix] for k in ("mlwind", "point_blend")}
    pairs = paired_daily(d, obs, u, v, np.isfinite(u + v), pred)
    extra = paired_points(dict(d, obs=obs), pred["trial"][0], pts)
    pd.concat([pairs, extra]).to_csv("pairs.csv", index=False, mode="x")
    fields = {name: np.stack(data, axis=-1) for name, data in pred.items()}
    fields.update(pts)
    scores = pd.DataFrame(assess(day, "projected", obs, measured, d["tpi"], fields))
    scores.to_csv("scores.csv", index=False, mode="x")
    lo, hi, c = expanded(h, day, d)
    limits = {k: envelope(lo[ix], hi[ix], c[ix], pred[k][0]) for k in ("control", "trees_only")}
    limits["trial"] = compare_bounds(e, pred["trial"][0])
    limits["packed"] = e["bounds"]
    rows = []
    for k, (left, right) in limits.items():
        for group, test in (
            ("all", True),
            ("high", d["tpi"] > 50),
            ("valley", d["tpi"] < -50),
            ("strong", obs > 8),
            ("strong_valley", (obs > 8) & (d["tpi"] < -50)),
        ):
            valid = test & np.isfinite(obs)
            if valid.any():
                rows.append(
                    dict(
                        day=day,
                        group=group,
                        method=k,
                        **evaluate(obs[valid], left[valid], right[valid]),
                    )
                )
    pd.DataFrame(rows).to_csv("bounds.csv", mode="x", index=False)
    print(day, "peak speed and residual", s["peak"].max(), s["residual"].max())


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
