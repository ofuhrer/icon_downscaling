"""Separate input, station and projection errors, then test retaining more background wind."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_national_score import read
from .corridor_readback import JOBS
from .corridor_stages import CASES
from .corridor_stream_score import observations
from .daily import sealed
from .dense_score import speed_metrics
from .increment_screen import TRACE, response
from .produce import bounded_target, digest
from .stage_score import align, crossings


def retain(target, base, surface):
    """Relax half the reduction where both background estimates suggest strong flow."""
    if any(
        x.shape != target.shape or not np.isfinite(x).all() or x.min() < 0
        for x in (target, base, surface)
    ):
        raise ValueError("invalid wind speeds")
    common = np.minimum(base, surface)
    weight = 0.5 * np.clip((common - 4) / 4, 0, 1)
    return target + weight * np.maximum(common - target, 0)


def streamed(root, folder, day):
    src = sealed(root / "corridor-6036246", day)
    if digest(src) != CASES[day][2]:
        raise ValueError("different test sample")
    d = observations(root, day)
    with np.load(src) as a, np.load(sealed(folder, day)) as t:
        if t["site_sha"] != digest(src):
            raise ValueError("different trace")
        for k in ("ending_utc", "ids"):
            np.testing.assert_array_equal(t[k], d[k])
            np.testing.assert_array_equal(a[k], d[k])
        for k in ("counts", "excluded", "e", "n"):
            np.testing.assert_array_equal(a[k], d[k])
        scale = t["scale"]
        np.testing.assert_allclose(scale, np.ones(len(d["ids"])), atol=1e-6, rtol=0)
        base = t["initial"][..., 0] * scale
        gp, center = a["targets"].transpose(1, 0, 2)
        target = bounded_target(base, gp, center)
        np.testing.assert_allclose(t["target"], target, atol=1e-9, rtol=0)
        slope = response(t["initial"] * scale[:, None], t["adjusted"] * scale[:, None], target)[
            ..., 0
        ]
        np.testing.assert_allclose(
            (base + slope * (target - base)) / scale, t["adjusted"][..., 0], atol=1e-10, rtol=0
        )
        return d, a["raw"], gp, center, base, slope, a["wind"][:, 0], scale


def development(root, day, coords, scale):
    _, _, d, s, _ = read(root, root / f"corridor-{JOBS[day]}")
    src = sealed(root / "stages-6034400", "sample")
    if digest(src) != TRACE:
        raise ValueError("wrong development trace")
    with np.load(src) as t:
        wind = align(t, d)
    for k in ("ids", "e", "n"):
        np.testing.assert_array_equal(d[k], coords[k])
    initial = wind["initial"] * scale[:, None]
    slope = response(initial, wind["adjusted"] * scale[:, None], d["gp"])[..., 0]
    return (
        d,
        d["rea"],
        s["speed"],
        s["conditional"],
        initial[..., 0],
        slope,
        s["trial_speed"],
        scale,
    )


def analyze(day, d, surface, gp, center, base, slope, final, scale):
    target = bounded_target(base, gp, center)

    def update(t):
        return (base + slope * (t - base)) / scale

    adjusted = update(target)
    variants = dict(
        surface=surface,
        gp=gp,
        corrected=center,
        bounded=target,
        background=base / scale,
        adjusted=adjusted,
        projected=final,
        relax=update(retain(target, base, base)),
        consensus=update(retain(target, base, surface)),
    )
    y = d["obs"]
    if any(
        v.shape != y.shape or not np.isfinite(v).all() or v.min() < 0 for v in variants.values()
    ):
        raise ValueError("missing comparison")
    records, transitions = [], []
    for group, sites in [
        ("all", np.ones(len(d["ids"]), bool)),
        ("high", d["tpi"] > 50),
        ("valley", d["tpi"] < -50),
    ] + [(id_, d["ids"] == id_) for id_ in d["ids"]]:
        sites = sites & np.isfinite(y).any(0)
        if not sites.any():
            continue
        obs = y[:, sites]
        event = obs > 8
        for name, speed in variants.items():
            values = speed[:, sites]
            records.append(
                dict(
                    day=day,
                    group=group,
                    stage=name,
                    **speed_metrics(obs, values),
                    strong_obs=obs[event].mean() if event.any() else np.nan,
                    strong_mean=values[event].mean() if event.any() else np.nan,
                    strong_mae=abs(obs - values)[event].mean() if event.any() else np.nan,
                )
            )
        for start, end in [
            ("background", "adjusted"),
            ("adjusted", "projected"),
            ("adjusted", "relax"),
            ("adjusted", "consensus"),
        ]:
            transitions.append(
                dict(
                    day=day,
                    group=group,
                    before=start,
                    after=end,
                    **crossings(obs, variants[start][:, sites], variants[end][:, sites]),
                )
            )
    return records, transitions


def run(root, folder):
    scores, changes = [], []
    current = {day: streamed(root, folder, day) for day in CASES}
    first, second = current.values()
    coords, scale = first[0], first[-1]
    np.testing.assert_array_equal(scale, second[-1])
    for k in ("ids", "e", "n"):
        np.testing.assert_array_equal(coords[k], second[0][k])
    for day in ["2020-02-11", "2020-07-15", *CASES]:
        data = current[day] if day in CASES else development(root, day, coords, scale)
        rows, transitions = analyze(day, *data)
        scores.extend(rows)
        changes.extend(transitions)
    pd.DataFrame(scores).to_csv("stages.csv", index=False, mode="x")
    pd.DataFrame(changes).to_csv("crossings.csv", index=False, mode="x")


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
