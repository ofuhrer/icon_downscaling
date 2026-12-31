"""Station grid screen and projected verification against the archived national days."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional_grid import CASES, hours
from .conditional_grid_score import reference, paired_daily, surface_controls
from .score_directions import angle_error
from .corridor_grid import TREES
from .daily import sealed
from .dense_score import speed_metrics
from .increment_screen import response, TRACE
from .produce import digest, bounded_target
from .retain_holdout import HICAR
from .stage_score import align


def assess(day, stage, obs, measured, tpi, fields):
    mag, u, v = np.moveaxis(measured, -1, 0)
    rows = []
    for label, group in (
        ("all", np.ones(len(tpi), bool)),
        ("high", tpi > 50),
        ("valley", tpi < -50),
    ):
        mask = group & np.isfinite(obs).any(axis=0)
        ok = np.isfinite(u + v) & mask
        for name, wind in fields.items():
            speed, vector = (
                (wind, np.nan)
                if wind.ndim == 2
                else (
                    wind[..., 0],
                    np.hypot(wind[..., 1] - u, wind[..., 2] - v)[ok].mean() if ok.any() else np.nan,
                )
            )
            angle_mask = ok & (mag >= 1) & (np.hypot(u, v) > 1e-6)
            angle = np.nan
            if wind.ndim == 3 and angle_mask.any():
                angle = angle_error(
                    u[angle_mask], v[angle_mask], wind[..., 1][angle_mask], wind[..., 2][angle_mask]
                ).mean()
            rows.append(
                dict(
                    day=day,
                    angle_n=int(angle_mask.sum()) if wind.ndim == 3 else 0,
                    angle=angle,
                    stage=stage,
                    group=label,
                    method=name,
                    vector_error=vector,
                    **speed_metrics(obs[:, mask], speed[:, mask]),
                )
            )
    return rows


SCREENS = {
    "2020-02-11": "aeb95448e6bf91d3cd48f7bd2066ad47ea4181a9acaa35045a1c794bd65fa781",
    "2020-07-15": "73a548e99e1471ee7fe4a7427b04b85f5300b38d4eee0c6300677f324306d244",
    "2023-01-01": "895a0f8ca793f11638859d2a2a67544cc973a41e764ae9e0f2dc9de2b9c8dbbd",
}


LINEAR = {
    "2020-02-11": "c81192546f1f85c70742404c6308b0498c3241795cfbcb611641c3a6e4bc46f2",
    "2020-07-15": "519c966c6b5c7b120b0b36d627017eb96f7dca40a3d98d1271d903e98d155ffb",
    "2023-01-01": "82d35d06ff2c08db210e2594bfa77924851f87ed0f5a33b8e6a298161de787ba",
}
LINEAR_REV = "4d2d260ffedde4ee63abb24c4729bdc91f0eb0b9"


def check(h, folder, trial=None):
    rows = []
    linear = digest(folder / "2020-02-11.npz") == LINEAR["2020-02-11"]
    screens = LINEAR if linear else SCREENS
    for day in CASES:
        d = reference(h, day)
        path = folder / (day + ".npz")
        if not path.with_suffix(".npz.ready").is_file() or digest(path) != screens[day]:
            raise ValueError("unpublished cells")
        with np.load(path) as cells:
            if cells["table_sha"] != TREES or cells["control_sha"] != CASES[day][3]:
                raise ValueError("wrong comparison")
            for name, other in (
                ("ids", "ids"),
                ("ending_utc", "ending_utc"),
                ("speed", "gp"),
                ("raw", "rea"),
            ):
                np.testing.assert_array_equal(cells[name], d[other])
            new = cells["conditional"]

        def score(stage, fields, ix=slice(None)):
            return assess(day, stage, d["obs"][ix], d["measured"][ix], d["tpi"], fields)

        rows.extend(score("target", dict(original=d["gp"], directional=new)))
        if day.startswith("2020"):
            trace = sealed(h / "stages-6034400", "sample")
            if digest(trace) != TRACE:
                raise ValueError("changed column trace")
            with np.load(trace) as f:
                fixed = align(f, d)
            a, b = fixed["initial"], fixed["adjusted"]
            derivative = response(a, b, d["gp"])
            original = a + derivative * (d["gp"] - a[..., 0])[..., None]
            np.testing.assert_allclose(original, b, atol=1e-10, rtol=0)
            changed = a + derivative * (new - a[..., 0])[..., None]
            goal = bounded_target(a[..., 0], d["gp"], new)
            limited = a + derivative * (goal - a[..., 0])[..., None]
            rows.extend(
                score("adjusted", dict(original=original, directional=changed, bounded=limited))
            )
        if trial is not None:
            rev, hicar, date, mode = (trial / "sources").read_text().splitlines()
            if date not in CASES or hicar != HICAR:
                raise ValueError("unknown day or model")
            if day != date:
                continue
            ix = hours(mode)
            with np.load(sealed(trial, "sample")) as f, np.load(path) as cells:
                if f["revision"] != rev or f["update"] != "bounded_trial":
                    raise ValueError("different driver")
                if linear and (
                    rev != LINEAR_REV or f["weather"] != "linear" or cells["weather"] != "linear"
                ):
                    raise ValueError("wrong wind interpolation")
                for k in ("control_sha", "ids", "table_sha"):
                    np.testing.assert_array_equal(f[k], cells[k])
                for k in ("speed", "conditional", "raw", "ending_utc"):
                    np.testing.assert_array_equal(f[k], cells[k][ix])
                control = np.stack([f["control_" + k] for k in ("speed", "u", "v")], axis=-1)
                np.testing.assert_array_equal(
                    control,
                    np.stack([d[k][ix] for k in ("hybrid", "hybrid_u", "hybrid_v")], axis=-1),
                )
                changed = np.stack([f["trial_" + k] for k in ("speed", "u", "v")], axis=-1)
                rows.extend(score("projected", dict(original=control, bounded=changed), ix))
                models = surface_controls(d, f, ix)
                _, u, v = np.moveaxis(d["measured"][ix], -1, 0)
                paired = paired_daily(d, d["obs"][ix], u, v, np.isfinite(u + v), models)
                paired.to_csv("paired.csv", mode="x", index=False)
                print("peak, maximum residual", f["peak"].max(), f["residual"].max())
    frame = pd.DataFrame(rows)
    frame.to_csv("screen.csv", mode="x", index=False)
    print(frame[frame.group == "all"].round(4).to_string(index=False))


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
