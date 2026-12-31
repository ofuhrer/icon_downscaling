"""Verify a national conditional replay against original products and independent GP cells."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional import correct
from .conditional_grid import CASES, FOLDS, TRANSFER, hours
from .conditional_score import losses
from .daily import sealed
from .exceedance import probability
from .holdout import MODEL
from .portable import Frozen
from .produce import digest
from .residual_screen import REFERENCES
from .retain_holdout import HICAR
from .score_directions import angle_error
from .score_pair import spatial_difference
from .vector_control import controls
from .spread import CASES as INTERVALS
from .variance import intervals

DAYS = {
    "2020-02-11": "febdaily-fe5b925",
    "2020-07-15": "juldaily-be8b520",
    "2023-01-01": "verify-2023-6034676-be98844",
}
REPLICA = "50668af745ede68b5de86ddb977b6b95f8eaff36d63d438b7f881aba8f52beb3"


def reference(h, day):
    folder = DAYS[day]
    path = h / folder / "paired.npz"
    if digest(path) != REFERENCES.get(folder, REPLICA):
        raise ValueError("wrong held-out observations")
    with np.load(path) as data:
        d = dict(data)
    if day in INTERVALS:
        job, sha = INTERVALS[day]
        sample = sealed(h / f"intervals-{job}", "sample")
        if digest(sample) != sha:
            raise ValueError("changed station uncertainty")
        with np.load(sample) as a, np.load(h / "calibration-d1b7f5d/locations.npz") as loc:
            use = loc["test"]
            np.testing.assert_array_equal(a["ids"][use], d["ids"])
            for k in ["posterior_sha", "ending_utc"]:
                np.testing.assert_array_equal(a[k], d[k])
            np.testing.assert_array_equal(a["gp"][:, use], d["gp"])
            d.update(mu=a["mu"][:, use], sd=a["sd"][:, use])
    return d


def overlap(test, pilot):
    np.testing.assert_array_equal(test["ending_utc"][1:2], pilot["ending_utc"])
    for k in ("control_sha", "table_sha", "ids", "tpi", "revision"):
        np.testing.assert_array_equal(test[k], pilot[k])
    for k in (
        "control_speed",
        "control_u",
        "control_v",
        "trial_speed",
        "trial_u",
        "trial_v",
        "conditional",
        "lower",
        "upper",
        "speed",
        "peak",
    ):
        np.testing.assert_array_equal(test[k][1:2], pilot[k])
    print("matched second hour")


def surface_controls(d, b, ix):
    """Keep the 1 km direction fixed and change the scalar speed only."""
    u, v = d["rea_u"][ix], d["rea_v"][ix]
    raw = d["rea"][ix]
    np.testing.assert_allclose(raw, np.hypot(u, v), atol=1e-5, rtol=0)
    gp = b["conditional"]
    result = {}
    for name, speed in [
        ("target", gp),
        ("target_blend", 0.75 * gp + 0.25 * raw),
        ("blend", d["blend"][ix]),
    ]:
        x, y = controls(speed, u, v)["gp_speed"]
        result[name] = (speed, x, y)
    for key in ("control", "trial"):
        result[key] = tuple(b[key + "_" + k] for k in ("speed", "u", "v"))
    return result


def paired_daily(d, obs, u, v, vec, models):
    rows = []
    for metric, valid in [("speed", np.isfinite(obs)), ("vector", vec)]:
        sites = valid.any(0)

        def losses_for_site(key):
            mid, x, y = models[key]
            err = abs(mid - obs) if metric == "speed" else np.hypot(x - u, y - v)
            if not np.isfinite(err[valid]).all():
                raise ValueError("incomplete daily comparison")
            return np.nanmean(np.where(valid, err, np.nan)[:, sites], 0)

        trial = losses_for_site("trial")
        for key in models:
            if key == "trial":
                continue
            base = losses_for_site(key)
            result = spatial_difference(
                d["e"][sites], d["n"][sites], np.zeros_like(trial), trial, base
            )
            rows.append(
                dict(
                    metric=metric,
                    control=key,
                    trial_error=trial.mean(),
                    base_error=base.mean(),
                    **result,
                )
            )
    return pd.DataFrame(rows)


def run(h, folder, pilot=None):
    source = (folder / "sources").read_text().splitlines()
    day, mode = source[2:4]
    ix = hours(mode)
    name = CASES[day][2]
    path = h / (
        "conditional-transfer-97117fd/calibration.npz"
        if name == "table"
        else "conditional-check-692984b/year/tables.npz"
    )
    sha = TRANSFER if name == "table" else FOLDS
    model = h / "portable-be2fa5e/frozen.npz"
    if digest(path) != sha or digest(model) != MODEL:
        raise ValueError("changed calibration")
    gp = Frozen(model)
    d = reference(h, day)
    with np.load(sealed(folder, "sample")) as sample, np.load(path) as f:
        b = dict(sample)
        table = f[name]
    if (
        source[:2] != ["12819e2aa89f3cb2d63501ca2a9554b30de077de", HICAR]
        or b["revision"] != source[0]
        or source[4] != ",".join(d["ids"])
        or b["control_sha"] != d["product_sha"]
        or b["table_sha"] != sha
        or not np.isfinite(b["residual"]).all()
        or b["residual"].max() > 1e-8
    ):
        raise ValueError("unexpected replay")
    if mode == "day" and day == "2020-02-11" and not pilot:
        raise ValueError("missing storm pilot")
    if pilot:
        with np.load(sealed(pilot, "sample")) as prior:
            overlap(b, prior)
    np.testing.assert_array_equal(d["ids"], b["ids"])
    np.testing.assert_array_equal(d["ending_utc"][ix], b["ending_utc"])
    np.testing.assert_array_equal(d["gp"][ix], b["speed"])
    for k, original in zip(["speed", "u", "v"], ["hybrid", "hybrid_u", "hybrid_v"], strict=True):
        np.testing.assert_array_equal(b["control_" + k], d[original][ix])
    mu, sd = d["mu"][ix], d["sd"][ix]
    mean = gp.moments(mu, sd)[0]
    np.testing.assert_allclose(mean, b["speed"], rtol=0, atol=1e-5)
    a, c = correct(table, mean, d["rea"][ix], b["tpi"], mu, sd)
    for k, v in zip(
        ["conditional", "lower", "upper"], [gp.moments(a, c)[0], *intervals(gp, a, c)], strict=True
    ):
        np.testing.assert_allclose(b[k], v, atol=2e-5, rtol=0)
    print("verified original fields and calibrated GP at all targets", len(ix))
    obs = d["obs"][ix]
    speed, u, v = np.moveaxis(d["measured"][ix], -1, 0)
    vec = np.isfinite(u + v) & d["smn"]
    angle = vec & (speed >= 1) & (np.hypot(u, v) > 1e-6)
    models = surface_controls(d, b, ix)
    for _, x, y in models.values():
        angle &= np.hypot(x, y) > 1e-6
    if mode == "day":
        paired_daily(d, obs, u, v, vec, models).to_csv("daily.csv", mode="x", index=False)
    rows = []
    for label, (mid, x, y) in models.items():
        m, s = (mu, sd) if label in ("control", "blend") else (a, c)
        baseline = gp.moments(m, s)[0]
        shift = mid - baseline
        lower, upper = intervals(gp, m, s)
        values = (
            mid,
            (lower + shift).clip(min=0),
            (upper + shift).clip(min=0),
            probability(gp, m, s, 8 - shift),
        )
        for group, sel in [
            ("all", np.ones(len(d["ids"]), bool)),
            ("valley", d["tpi"] < -50),
            ("high", d["tpi"] > 50),
        ]:
            sites = sel & np.isfinite(obs).any(0)
            if not sites.any():
                continue
            windy = angle & sites
            strong = (obs > 8) & sites
            dist = np.hypot(x - u, y - v)[vec & sites]
            rows.append(
                dict(
                    group=group,
                    method=label,
                    sites=sites.sum(),
                    **losses(obs[:, sites], tuple(t[:, sites] for t in values)),
                    vector_n=len(dist),
                    vector_mae=dist.mean() if len(dist) else np.nan,
                    direction_n=windy.sum(),
                    degrees=angle_error(x[windy], y[windy], u[windy], v[windy]).mean()
                    if windy.any()
                    else np.nan,
                    strong_mae=abs(mid - obs)[strong].mean() if strong.any() else np.nan,
                )
            )
    frame = pd.DataFrame(rows)
    frame.to_csv("grid.csv", index=False, mode="x")
    print(
        frame[
            [
                "group",
                "method",
                "n",
                "mae",
                "hits",
                "false",
                "strong_mae",
                "vector_mae",
                "degrees",
                "coverage",
                "score",
                "brier",
            ]
        ]
        .round(4)
        .to_string(index=False)
    )


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
