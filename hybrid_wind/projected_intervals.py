"""Evaluate alternative 90% intervals while leaving the projected winds unchanged."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .bounded_replay import REFERENCE
from .conditional import correct
from .conditional_grid import CASES, FOLDS
from .conditional_grid_score import reference
from .daily import sealed
from .holdout import MODEL
from .interval_transfer import evaluate
from .portable import Frozen
from .produce import digest
from .variance import intervals
from .year_samples import available, key, verify

EXPANDED = "97eb909183d9f31c5d5060bf3ad6e88d696d0845503d080865cef31db4fea3aa"
ANNUAL = "95aa24bf8ea3ae9a7467542bab609df555064f6b7fe99363097aa4676ddb3e86"


def translate(lo, hi, mean, speed):
    if (
        any(x.shape != speed.shape or not np.isfinite(x).all() for x in (lo, hi, mean, speed))
        or np.any(lo > mean)
        or np.any(mean > hi)
        or np.any(speed < 0)
    ):
        raise ValueError("invalid translated interval")
    return (lo - mean + speed).clip(min=0), hi - mean + speed


def envelope(lo, hi, mean, speed):
    """Include both statistical and translated bounds, with no fitted factor."""
    left, right = translate(lo, hi, mean, speed)
    return np.minimum(lo, left), np.maximum(hi, right)


def assess(gp, day, d, cell_tpi, tables, *, subset=None):
    mu, sd = d["mu"], d["sd"]
    wind = d["hybrid"]
    mean = gp.moments(mu, sd)[0]
    np.testing.assert_allclose(d["gp"], mean, atol=1e-5, rtol=0)
    bands = dict(original=translate(*intervals(gp, mu, sd), mean, wind))
    if "loo_factor" in d:
        w = d["loo_factor"][:, None] * (d["upper"] - d["lower"]) * 0.5
        bands["loo"] = (wind - w).clip(min=0), wind + w
    for name, table in tables.items():
        a, b = correct(table, mean, d["rea"], cell_tpi, mu, sd)
        center = gp.moments(a, b)[0]
        lo, hi = intervals(gp, a, b)
        bands[name] = translate(lo, hi, center, wind)
        bands[name + "_statistical"] = lo, hi
        bands[name + "_envelope"] = envelope(lo, hi, center, wind)
    y = d["obs"]
    for label, mask in [
        ("all", np.ones_like(y, bool)),
        ("high", d["tpi"] > 50),
        ("valley", d["tpi"] < -50),
        ("strong", y > 8),
    ]:
        ok = mask & np.isfinite(y)
        if subset is not None:
            ok &= subset[:, None]
        if not ok.any():
            continue
        for method, (lo, hi) in bands.items():
            yield dict(
                day=day,
                group=label,
                method=method,
                outside_center=((wind < lo) | (wind > hi))[ok].sum(),
                **evaluate(y[ok], lo[ok], hi[ok]),
            )


def read_days(h, samples):
    days = available(samples / "selection.json")
    if len(days) == 365:
        raise ValueError("use the annual protocol for a full year")
    verify(h.parent, samples, days)
    with np.load("paired.npz") as paired:
        d = dict(paired)
    parts = []
    for day, sha, _ in days:
        path = sealed(samples / key(day), "sample")
        if digest(path) != sha:
            raise ValueError("changed posterior")
        with np.load(path) as a:
            parts.append(np.stack([a["mu"], a["sd"]]))
    d["mu"], d["sd"] = np.concatenate(parts, axis=1)
    return d


def new_rows(ends, samples, previous):
    old = {d: (sha, grid) for d, sha, grid in available(previous)}
    curr = {d: (sha, grid) for d, sha, grid in available(samples)}
    if not old.items() < curr.items():
        raise ValueError("earlier dates must be unchanged")
    dates = np.array(sorted(curr.keys() - old.keys()), dtype="datetime64[h]")
    keep = np.isin(ends - np.timedelta64(1, "h"), dates[:, None] + np.arange(24))
    if keep.sum() != len(dates) * 24 or len(np.unique(ends[keep])) != keep.sum():
        raise ValueError("incomplete added days")
    return keep


def run(h, samples=None, previous=None):
    model = h / "portable-be2fa5e/frozen.npz"
    original = h / "conditional-check-692984b/year/tables.npz"
    expanded = h / "extra-check-958211d/tables.npz"
    annual = h / "mast-transfer-93be8a6/tables.npz"
    if tuple(map(digest, (model, original, expanded, annual))) != (MODEL, FOLDS, EXPANDED, ANNUAL):
        raise ValueError("wrong frozen predictor or table")
    gp = Frozen(model)
    with np.load(annual) as f:
        transfer = {k: f[k] for k in ("dated", "expanded")}
    records = []
    for day, (job, sha) in REFERENCE.items():
        d = reference(h, day)
        path = sealed(h / f"conditional-{job}", "sample")
        if digest(path) != sha:
            raise ValueError("wrong national trial")
        with np.load(path) as a:
            for k in ("ids", "ending_utc"):
                np.testing.assert_array_equal(d[k], a[k])
            np.testing.assert_array_equal(d["hybrid"], a["control_speed"])
            if day == "2020-02-11":
                ids, tpi = a["ids"], a["tpi"]
            np.testing.assert_array_equal(ids, a["ids"])
            np.testing.assert_array_equal(tpi, a["tpi"])
        tables = transfer
        if day.startswith("2020"):
            fold = CASES[day][2]
            with np.load(original) as base, np.load(expanded) as extra:
                tables = dict(dated=base[fold], expanded=extra[fold])
        records.extend(assess(gp, day, d, tpi, tables))
    if samples is not None:
        d = read_days(h, samples)
        np.testing.assert_array_equal(ids, d["ids"])
        records.extend(assess(gp, "2019", d, tpi, transfer))
        if previous is not None:
            keep = new_rows(
                d["ending_utc"], samples / "selection.json", previous / "selection.json"
            )
            records.extend(assess(gp, "added", d, tpi, transfer, subset=keep))
    df = pd.DataFrame(records)
    df.to_csv("bands.csv", mode="x", index=False)
    print(df[df.group == "all"].round(4).to_string(index=False))


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
