"""Compare locked projected trials with surface predictors at matched stations."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .bounded_replay import REFERENCE
from .conditional_grid import hours
from .conditional_grid_score import reference, paired_daily, surface_controls
from .daily import sealed
from .dense_score import speed_metrics
from .interval_transfer import evaluate
from .produce import digest
from .retain_holdout import HICAR
from .score_directions import angle_error

REV = "bc4a77f2e470c0f0fcecba5e8680f9e6645ed5f7"


def validate(data, ids, ends, sha):
    if data["revision"] != REV or data["source_sha"] != sha:
        raise ValueError("unsupported trial")
    np.testing.assert_array_equal(ids, data["ids"])
    np.testing.assert_array_equal(ends, data["ending_utc"])
    if data["summary"].shape != (len(ends), 3) or data["residual"].shape != (len(ends),):
        raise ValueError("missing diagnostics")
    if any(not np.isfinite(data[k]).all() for k in ("speed", "u", "v", "summary", "residual")):
        raise ValueError("missing values")
    if (
        np.any(abs(data["residual"]) > 1e-8)
        or np.any(data["residual"] < 0)
        or np.any(np.hypot(data["u"], data["v"]) > data["speed"] + 2e-5)
        or np.any(data["speed"].max(1) > data["summary"][:, 0])
    ):
        raise ValueError("invalid physical checks")


def check_overlap(b, p):
    for k in ("source_sha", "revision", "ids"):
        np.testing.assert_array_equal(b[k], p[k])
    for k in ("ending_utc", "speed", "u", "v", "summary", "residual"):
        np.testing.assert_array_equal(b[k][1:2], p[k])


def score(h, folder, pilot=None):
    coord, pin, day, mode = (folder / "sources").read_text().splitlines()
    if (coord, pin) != (REV, HICAR):
        raise ValueError("changed run version")
    ix = hours(mode)
    job, sha = REFERENCE[day]
    d = reference(h, day)
    source = sealed(h / f"conditional-{job}", "sample")
    if digest(source) != sha:
        raise ValueError("changed control")
    with np.load(sealed(folder, "sample")) as f, np.load(source) as a:
        b = dict(f)
        np.testing.assert_array_equal(d["ids"], a["ids"])
        np.testing.assert_array_equal(d["ending_utc"], a["ending_utc"])
        validate(b, d["ids"], d["ending_utc"][ix], sha)
        if day == "2020-02-11" and mode == "day":
            if not pilot:
                raise ValueError("need the storm pilot")
            with np.load(sealed(pilot, "sample")) as p:
                check_overlap(b, p)
            print("matched pilot")
        old = {
            k: a[k][ix]
            for k in [
                "conditional",
                "lower",
                "upper",
                "trial_speed",
                "trial_u",
                "trial_v",
                "control_speed",
                "control_u",
                "control_v",
            ]
        }
    models = surface_controls(d, old, ix)
    models["conditional"] = models.pop("trial")
    models["trial"] = tuple(b[k] for k in ("speed", "u", "v"))
    if "hicar" in d:
        models["hicar"] = tuple(d[k][ix] for k in ("hicar", "hicar_u", "hicar_v"))
    speed, u, v = np.moveaxis(d["measured"][ix], -1, 0)
    obs = d["obs"][ix]
    vec = np.isfinite(u + v) & d["smn"]
    angle = vec & (speed >= 1) & (np.hypot(u, v) > 1e-6)
    for _, x, y in models.values():
        angle &= np.hypot(x, y) > 1e-6
    rows = []
    for group, keep in [
        ("all", np.ones(len(d["ids"]), bool)),
        ("high", d["tpi"] > 50),
        ("valley", d["tpi"] < -50),
        ("ground_smn", d["ground"] & d["smn"]),
    ]:
        sites = keep & np.isfinite(obs).any(0)
        if not sites.any():
            continue
        valid = np.isfinite(obs) & sites
        strong = (obs > 8) & sites
        windy = angle & sites
        for name, (mid, x, y) in models.items():
            metrics = {}
            if name in ("trial", "conditional"):
                delta = mid - old["conditional"]
                band = evaluate(
                    obs[valid],
                    np.maximum(0, old["lower"] + delta)[valid],
                    (old["upper"] + delta)[valid],
                )
                metrics = dict(coverage=band["coverage"], interval_score=band["score"])
            distance = np.hypot(x - u, y - v)[vec & sites]
            rows.append(
                dict(
                    group=group,
                    method=name,
                    **speed_metrics(obs[:, sites], mid[:, sites]),
                    **metrics,
                    strong=abs(mid - obs)[strong].mean() if strong.any() else np.nan,
                    vectors=len(distance),
                    vector=distance.mean() if len(distance) else np.nan,
                    angles=windy.sum(),
                    direction=angle_error(x[windy], y[windy], u[windy], v[windy]).mean()
                    if windy.any()
                    else np.nan,
                )
            )
    frame = pd.DataFrame(rows)
    frame.to_csv("metrics.csv", index=False, mode="x")
    print(day, mode, "mean cell changes", b["summary"][:, 1:].mean(0))
    print(
        frame[frame.group == "all"][
            [
                "method",
                "n",
                "mae",
                "bias",
                "strong",
                "hits",
                "false",
                "vector",
                "direction",
                "coverage",
            ]
        ]
        .round(5)
        .to_string(index=False)
    )
    if mode == "day":
        paired = paired_daily(d, obs, u, v, vec, models)
        paired.to_csv("paired.csv", index=False, mode="x")
        print(
            paired[paired.control.isin(["control", "conditional", "target_blend"])]
            .round(4)
            .to_string(index=False)
        )


if __name__ == "__main__":
    score(*map(Path, sys.argv[1:]))
