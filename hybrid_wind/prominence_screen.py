"""Retrospective pre-projection screen of a capped relaxation on prominent terrain."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .bounded_replay import REFERENCE
from .corridor_national_score import read
from .corridor_readback import JOBS
from .corridor_stage_score import streamed
from .corridor_stages import CASES
from .daily import sealed
from .dense_score import speed_metrics
from .increment_screen import TRACE, response
from .produce import bounded_target, digest
from .season_budget import SAMPLE, groups, read as load
from .season_sample import WAVES
from .stage_score import align
from .stages import increment


def relax(base, target, prominence):
    """Reduce a downward target change by up to one fifth and at most 1 m/s."""
    if (
        base.ndim != 2
        or base.shape != target.shape
        or prominence.shape != base.shape[1:]
        or not np.isfinite(base + target + prominence).all()
        or np.any(np.minimum(base, target) < 0)
    ):
        raise ValueError("invalid wind or grid prominence")
    weight = 0.2 * np.clip((prominence.astype(float) - 50) / 150, 0, 1)
    return target + weight * np.clip(base - target, 0, 5)


def replay(root, day, static, grid_tpi, scale):
    folder = root / ("corridor-6036339" if day in CASES else "season-results/trace")
    sample = root / ("corridor-6036246" if day in CASES else "season-results")
    with np.load(sealed(folder, day)) as t:
        if digest(sealed(sample, day)) != t["site_sha"]:
            raise ValueError("different source")
        np.testing.assert_array_equal(t["ids"], static["ids"])
        np.testing.assert_array_equal(t["scale"], scale)
        np.testing.assert_array_equal(t["ending_utc"], np.datetime64(day, "h") + np.arange(1, 25))
        b = t["initial"] * scale[:, None]
        target = t["target"]
        changed = relax(b[..., 0], target, grid_tpi)
        slope = response(b, t["adjusted"] * scale[:, None], target)
        trial = t["adjusted"] + slope * (changed - target)[..., None] / scale[:, None]
        # Re-run the two endpoint increments to check the analytic response.
        direct = []
        uv, mix, agl = t["uv"], t["mix"], t["agl"]
        for h, goal in enumerate(changed):
            u, v = np.moveaxis(increment(uv[h : h + 2], goal, mix, agl), 1, 0)
            direct.append(np.hypot(u, v).mean(0) / scale)
        np.testing.assert_allclose(trial[..., 0], direct, atol=1e-9, rtol=0)
        return t["initial"], t["adjusted"], trial


def development(root, day, static, grid_tpi, scale):
    _, _, d, s, _ = read(root, root / f"corridor-{JOBS[day]}")
    for k in ("ids", "e", "n"):
        np.testing.assert_array_equal(d[k], static[k])
    path = sealed(root / "stages-6034400", "sample")
    if digest(path) != TRACE:
        raise ValueError("changed development trace")
    with np.load(path) as data:
        w = align(data, d)
    b = w["initial"] * scale[:, None]
    slope = response(b, w["adjusted"] * scale[:, None], d["gp"])
    target = bounded_target(b[..., 0], s["speed"], s["conditional"])

    def project_input(goal):
        return (b + slope * (goal - b[..., 0])[..., None]) / scale[:, None]

    return d, project_input(target), project_input(relax(b[..., 0], target, grid_tpi))


def score(label, d, original, trial, tpi):
    y = d["obs"]
    if original.shape != trial.shape or original.shape != (*y.shape, 3):
        raise ValueError("incompatible inputs")
    rows = []
    for name, mask in {**groups(tpi), **{k: d["ids"] == k for k in d["ids"]}}.items():
        keep = mask & np.isfinite(y).any(0)
        if not keep.any():
            continue
        obs = y[:, keep]
        vector = d["measured"][:, keep, 1:]
        good = np.isfinite(vector).all(-1)
        for kind, wind in (("standard", original), ("relaxed", trial)):
            err = np.linalg.norm(wind[:, keep, 1:] - vector, axis=-1)
            rows.append(
                dict(
                    period=label,
                    group=name,
                    method=kind,
                    sites=keep.sum(),
                    **speed_metrics(obs, wind[:, keep, 0]),
                    vector_n=good.sum(),
                    vector=err[good].mean() if good.any() else np.nan,
                )
            )
    return rows


def run(root):
    sample = load(root / "season-comparison-c2ac122/both/sample.npz", SAMPLE)
    controls = {day: streamed(root, root / "corridor-6036339", day) for day in CASES}
    static, *_, scale = controls["2019-01-09"]
    np.testing.assert_array_equal(static["ids"], sample["ids"])
    job, sha = REFERENCE["2020-02-11"]
    f = sealed(root / f"conditional-{job}", "sample")
    if digest(f) != sha:
        raise ValueError("changed grid")
    with np.load(f) as a:
        np.testing.assert_array_equal(static["ids"], a["ids"])
        grid_tpi = a["tpi"]
    rows = []
    for day in ("2020-02-11", "2020-07-15"):
        d, old, new = development(root, day, static, grid_tpi, scale)
        rows.extend(score(day, d, old, new, d["tpi"]))
    for day, (d, *_) in controls.items():
        _, old, new = replay(root, day, static, grid_tpi, scale)
        rows.extend(score(day, d, old, new, d["tpi"]))
    days = sorted(WAVES[0] + WAVES[1])
    np.testing.assert_array_equal(
        sample["ending"],
        (np.array(days, dtype="datetime64[h]")[:, None] + np.arange(1, 25)).ravel(),
    )
    initial, old, new = [
        np.concatenate(a)
        for a in zip(*(replay(root, day, static, grid_tpi, scale) for day in days), strict=True)
    ]
    np.testing.assert_array_equal(initial, sample["background"])
    np.testing.assert_array_equal(old, sample["adjusted"])
    rows.extend(score("sample", sample, old, new, static["tpi"]))
    frame = pd.DataFrame(rows)
    frame.to_csv("scores.csv", index=False)
    print(
        frame[frame.group.isin(["all", "high"])]
        .drop(columns=["n", "sites", "vector_n"])
        .round(4)
        .to_string(index=False)
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]))
