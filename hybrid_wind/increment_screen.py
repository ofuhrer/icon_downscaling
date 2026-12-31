"""Screen conditional speed increments at held-out 2020 stations before mass projection."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional_grid_score import reference
from .daily import sealed
from .dense_score import speed_metrics
from .produce import digest
from .replay import save
from .stage_score import align

TRACE = "bca04020fd3414b12e179236f31f074e756855e757829357762e882b8868e9fd"
DAYS = {
    "2020-02-11": (6034841, "9229c8e0fd162f4eefcd00b196afe1aa8cf7426f19cd801885edc07243b583b7"),
    "2020-07-15": (6034842, "50513095a5f36330e60838937afe4683c6d012081924778be83ee1fda6ec0163"),
}


def targets(base, gp, center, raw, lower, upper):
    if any(
        x.shape != base.shape or not np.isfinite(x).all() or x.min() < 0
        for x in (base, gp, center, raw, lower, upper)
    ) or np.any(upper <= lower):
        raise ValueError("invalid predictors")
    # For an undamped update the surface speed would be (B+3T)/4.
    # Invert this blend for T, using different treatments of background departures.
    desired = (4 * center - base) / 3
    return {
        "original": gp,
        "conditional": center,
        "bounded": np.clip(desired, np.minimum(gp, center), np.maximum(gp, center)),
        "anomaly": np.maximum(0, (4 * center - raw) / 3),
        "winsor": np.maximum(0, center + (np.clip(base, lower, upper) - base) / 3),
    }


def response(initial, adjusted, gp):
    """Linear derivative of the unprojected hourly speed and vector w.r.t. target."""
    gap = gp.astype(float) - initial[..., 0]
    if np.min(abs(gap)) < 1e-8 or initial[..., 0].min() < 1e-6:
        raise ValueError("unidentifiable target response")
    slope = (adjusted - initial) / gap[..., None]
    if (
        not np.isfinite(slope).all()
        or slope[..., 0].min() < 0
        or slope[..., 0].max() > 0.75000001
        or np.any(np.hypot(slope[..., 1], slope[..., 2]) > slope[..., 0] + 1e-8)
    ):
        raise ValueError("invalid increment derivative")
    return slope


def experiment(h, day, trace, pilot):
    job, sha = DAYS[day]
    file = sealed(h / f"conditional-{job}", "sample")
    if digest(file) != sha:
        raise ValueError("wrong conditional trial")
    d = reference(h, day)
    stages = align(trace, d)
    ix = slice(1, 2) if pilot else slice(None)
    initial, adjusted = (stages[k][ix] for k in ("initial", "adjusted"))
    gp = d["gp"][ix].astype(float)
    slope = response(initial, adjusted, gp)
    with np.load(file) as f:
        for k in ["ids", "ending_utc"]:
            np.testing.assert_array_equal(f[k], d[k])
        np.testing.assert_array_equal(f["speed"], d["gp"])
        trials = targets(
            initial[..., 0],
            gp,
            f["conditional"][ix].astype(float),
            d["rea"][ix].astype(float),
            f["lower"][ix],
            f["upper"][ix],
        )
    pred = {k: initial + slope * (t - initial[..., 0])[..., None] for k, t in trials.items()}
    np.testing.assert_allclose(pred["original"], adjusted, atol=1e-10, rtol=0)
    if pilot:
        save(Path("pilot.npz"), **pred)
    elif day == "2020-02-11":
        with np.load("pilot.npz") as p:
            for k, v in pred.items():
                np.testing.assert_array_equal(v[1:2], p[k])
    obs = d["obs"][ix]
    _, u, v = np.moveaxis(d["measured"][ix], -1, 0)
    stats = []
    for name, field in pred.items():
        mid, x, y = np.moveaxis(field, -1, 0)
        if np.any(np.hypot(x, y) > mid + 1e-8):
            raise ValueError("invalid mean wind")
        for group, mask in [
            ("all", np.ones(len(d["ids"]), bool)),
            ("high", d["tpi"] > 50),
            ("valley", d["tpi"] < -50),
        ]:
            use = mask & np.isfinite(obs).any(0)
            strong = (obs > 8) & use
            vec = np.isfinite(u + v) & use
            stats.append(
                dict(
                    day=day,
                    method=name,
                    group=group,
                    **speed_metrics(obs[:, use], mid[:, use]),
                    strong=np.mean(abs(mid - obs)[strong]) if strong.any() else np.nan,
                    vector=np.hypot(x - u, y - v)[vec].mean(),
                )
            )
    return stats


def run(h, mode):
    if mode not in ("pilot", "days"):
        raise ValueError("development days only")
    path = sealed(h / "stages-6034400", "sample")
    if digest(path) != TRACE:
        raise ValueError("changed development trace")
    with np.load(path) as t:
        frame = pd.DataFrame(
            [
                r
                for day in list(DAYS)[: 1 if mode == "pilot" else 2]
                for r in experiment(h, day, t, mode == "pilot")
            ]
        )
    frame.to_csv(mode + ".csv", index=False, mode="x")
    print(
        frame[frame.group == "all"][
            ["day", "method", "mae", "bias", "strong", "vector", "hits", "false", "csi"]
        ]
        .round(4)
        .to_string(index=False)
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
