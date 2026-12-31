"""Station grid screen and projected verification against the archived national days."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional_grid import CASES, hours
from .conditional_grid_score import reference
from .corridor_grid import TREES
from .daily import sealed
from .dense_score import speed_metrics
from .increment_screen import response, TRACE
from .produce import digest
from .retain_holdout import HICAR
from .stage_score import align


def assess(day, stage, obs, measured, tpi, fields):
    _, u, v = np.moveaxis(measured, -1, 0)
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
            rows.append(
                dict(
                    day=day,
                    stage=stage,
                    group=label,
                    method=name,
                    vector_error=vector,
                    **speed_metrics(obs[:, mask], speed[:, mask]),
                )
            )
    return rows


def check(h, folder, trial=None):
    rows = []
    for day in CASES:
        d = reference(h, day)
        path = folder / (day + ".npz")
        if not path.with_suffix(".npz.ready").is_file():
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
            rows.extend(score("adjusted", dict(original=original, directional=changed)))
        if trial is not None:
            rev, hicar, date, mode = (trial / "sources").read_text().splitlines()
            if date not in CASES or hicar != HICAR:
                raise ValueError("unknown day or model")
            if day != date:
                continue
            ix = hours(mode)
            with np.load(sealed(trial, "sample")) as f, np.load(path) as cells:
                if f["revision"] != rev:
                    raise ValueError("different driver")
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
                rows.extend(score("projected", dict(original=control, directional=changed), ix))
                print("peak, maximum residual", f["peak"].max(), f["residual"].max())
    frame = pd.DataFrame(rows)
    frame.to_csv("screen.csv", mode="x", index=False)
    print(frame[frame.group == "all"].round(4).to_string(index=False))


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
