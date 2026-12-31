"""Compare paired national wind trials and the expanded speed envelope at holdouts."""

from datetime import datetime
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .bounded_replay import REFERENCE
from .conditional import correct
from .conditional_grid import CASES
from .conditional_grid_score import reference, paired_daily, surface_controls
from .corridor_check import assess
from .corridor_domain import JOBS, REV, LINEAR_JOBS, LINEAR_REV
from .daily import sealed
from .envelope import envelope
from .holdout import MODEL
from .interval_transfer import evaluate
from .joint import calibration
from .portable import Frozen
from .produce import digest
from .score_pair import spatial_difference
from .variance import intervals

AUDITS = {
    "2020-02-11": (
        "7bdc13afa4ddaf73a5b47b81e94c3a99b9832fbd0ee30d46f70dbb725bb1cf60",
        "11c8d1c120113c8c438780fa4d925902d69d650c04cb2cd838d7693656150dc6",
    ),
    "2020-07-15": (
        "aa85f0982ca1fbd0b4711b22516bf2dd634f7e6c5950e4dd419ccef4f7fdd3b4",
        "0770be1119cf876188f841f249f78f233ec5a1c329c82583f1e6952c594bd2b5",
    ),
    "2023-01-01": (
        "d3e4f4a28c0e43b0f0a2f7cf4c899db8eb26b0359a3e1a62cec09f5529c3ffa1",
        "5f1e272bd5785dad26a1b4b11b7d045c49a7c769c8bc21886b20c30462e0a4ae",
    ),
}


def expanded(h, day, d):
    """Reconstruct the same statistical percentiles for each projected variant."""
    date = datetime.fromisoformat(day)
    expected, key = calibration(date)
    table = (
        h / ("extra-check-958211d" if date.year == 2020 else "mast-transfer-93be8a6") / "tables.npz"
    )
    model = h / "portable-be2fa5e/frozen.npz"
    job, sha = REFERENCE[day]
    path = sealed(h / f"conditional-{job}", "sample")
    if digest(table) != expected or digest(model) != MODEL or digest(path) != sha:
        raise ValueError("wrong interval source")
    gp = Frozen(model)
    mu, sd = d["mu"], d["sd"]
    mean = gp.moments(mu, sd)[0]
    np.testing.assert_allclose(mean, d["gp"], atol=1e-5, rtol=0)
    with np.load(path) as a, np.load(table) as p:
        for k in ("ids", "ending_utc"):
            np.testing.assert_array_equal(a[k], d[k])
        u, v = correct(p[key], mean, d["rea"], a["tpi"], mu, sd)
    return *intervals(gp, u, v), gp.moments(u, v)[0]


def coverage(day, d, limits, models):
    rows = []
    obs = d["obs"]
    for name, speed in models.items():
        lo, hi = envelope(*limits, speed)
        for group, mask in (
            ("all", True),
            ("strong", obs > 8),
            ("high", d["tpi"] > 50),
            ("valley", d["tpi"] < -50),
            ("strong_valley", (d["tpi"] < -50) & (obs > 8)),
        ):
            valid = mask & np.isfinite(obs)
            if valid.any():
                rows.append(
                    dict(
                        day=day,
                        group=group,
                        method=name,
                        **evaluate(obs[valid], lo[valid], hi[valid]),
                    )
                )
    return rows


def jumps(edges):
    """Return hourly across minus within differences for both models."""
    if edges.shape != (24, 2, 5) or not np.isfinite(edges).all() or np.any(edges[:, :, 0] <= 0):
        raise ValueError("missing edge statistics")
    means = edges[:, :, 1:3] / edges[:, :, 0, None]
    return means[:, 1] - means[:, 0]


def delta(old, new):
    np.testing.assert_array_equal(old[:, :, [0, 1, 3]], new[:, :, [0, 1, 3]])
    base, previous = jumps(old).T
    current = jumps(new)[:, 1]
    return dict(
        original=base.mean(),
        replicated=previous.mean(),
        linear=current.mean(),
        reduced_vs_replicated=int((current < previous).sum()),
        reduced_vs_original=int((current < base).sum()),
    )


def verify(h, day, directory, expected, job, rev, d):
    path = directory / (day + ".npz")
    if digest(path) != expected or not path.with_suffix(".npz.ready").is_file():
        raise ValueError("unverified domain audit")
    sample = sealed(h / f"corridor-{job}", "sample")
    with np.load(sample) as f, np.load(path) as a:
        if (
            a["day"] != day
            or a["control"] != CASES[day][3]
            or a["job"] != job
            or a["sample"] != digest(sample)
            or a["product"] != f["product_sha"]
            or f["revision"] != rev
            or f["control_sha"] != a["control"]
            or f["update"] != "bounded_trial"
        ):
            raise ValueError("different replay")
        for key, original in (
            ("ids", "ids"),
            ("ending_utc", "ending_utc"),
            ("speed", "gp"),
            ("raw", "rea"),
            ("control_speed", "hybrid"),
            ("control_u", "hybrid_u"),
            ("control_v", "hybrid_v"),
        ):
            np.testing.assert_array_equal(f[key], d[original])
        return dict(f), a["edges"]


def paired_points(d, trial, controls):
    """Speed-only comparisons, with no implied vector for station predictors."""
    obs = d["obs"]
    sites = np.isfinite(obs).any(axis=0)

    def losses(speed):
        errors = np.abs(obs - speed)
        if not np.isfinite(errors[np.isfinite(obs)]).all():
            raise ValueError("missing matched point")
        return np.nanmean(errors[:, sites], axis=0)

    new = losses(trial)
    rows = []
    for name, values in controls.items():
        base = losses(values)
        delta = spatial_difference(d["e"][sites], d["n"][sites], np.zeros_like(new), new, base)
        rows.append(
            dict(
                metric="speed",
                control=name,
                trial_error=new.mean(),
                base_error=base.mean(),
                **delta,
            )
        )
    return pd.DataFrame(rows)


def compare(h, directory):
    paired, scores, bounds, continuity, sites = [], [], [], [], []
    for day in CASES:
        d = reference(h, day)
        prev, new = AUDITS[day]
        old, a = verify(h, day, h / "corridor-6035860", prev, JOBS[day], REV, d)
        trial, b = verify(h, day, directory, new, LINEAR_JOBS[day], LINEAR_REV, d)
        np.testing.assert_array_equal(old["table_sha"], trial["table_sha"])
        continuity.append(dict(day=day, **delta(a, b)))
        models = surface_controls(d, trial, slice(None))
        models["replicated"] = tuple(old["trial_" + k] for k in ("speed", "u", "v"))
        if "hicar" in d:
            models["hicar"] = tuple(d[k] for k in ("hicar", "hicar_u", "hicar_v"))
        obs = d["obs"]
        _, u, v = np.moveaxis(d["measured"], -1, 0)
        points = dict(mlwind=d["mlwind"], point_blend=d["point_blend"])
        paired.append(paired_daily(d, obs, u, v, np.isfinite(u + v), models).assign(day=day))
        paired.append(paired_points(d, trial["trial_speed"], points).assign(day=day))
        fields = {k: np.stack(z, axis=-1) for k, z in models.items()}
        fields.update(points)
        scores.extend(assess(day, "projected", obs, d["measured"], d["tpi"], fields))
        for j, site in enumerate(d["ids"]):
            use = np.isfinite(obs[:, j])
            if not use.any():
                continue
            y = obs[use, j]
            for name, data in fields.items():
                speed = data if data.ndim == 2 else data[..., 0]
                x = speed[use, j]
                sites.append(
                    dict(
                        day=day,
                        site=site,
                        method=name,
                        tpi=d["tpi"][j],
                        n=len(y),
                        mean=y.mean(),
                        prediction=x.mean(),
                        mae=abs(y - x).mean(),
                        strong=(y > 8).sum(),
                        hits=((y > 8) & (x > 8)).sum(),
                        false=((y <= 8) & (x > 8)).sum(),
                    )
                )
        bounds.extend(
            coverage(
                day,
                d,
                expanded(h, day, d),
                {k: models[k][0] for k in ("control", "replicated", "trial")},
            )
        )
    for name, frame in (
        ("scores", pd.DataFrame(scores)),
        ("bounds", pd.DataFrame(bounds)),
        ("paired", pd.concat(paired)),
        ("continuity", pd.DataFrame(continuity)),
        ("sites", pd.DataFrame(sites)),
    ):
        frame.to_csv(name + ".csv", mode="x", index=False)


if __name__ == "__main__":
    compare(Path(sys.argv[1]), Path(sys.argv[2]))
