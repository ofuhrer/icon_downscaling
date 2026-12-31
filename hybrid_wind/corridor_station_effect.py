"""Isolate a single station's contribution to the 2005 versus 2020 network sensitivity."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .additional_reports import NETWORK
from .conditional import blocks
from .corridor_exposure_score import load
from .corridor_grid import TREES
from .corridor_score import setup
from .corridor_trees import evaluate
from .network_replay import inputs
from .produce import digest
from .replay import save

NETWORK_MASK = "86c051bab3925201031bd316da67f0791029ac9dcdb789d5f97508cc11685bae"
EARLY = "6f9f4d106285f919242e408741c7f5e698b1cace44b135e4359562572692c493"
WIDTH = "e3ab7893dc241538805504ee44ff796e0a5b9522823ae99474f29d10a30573b7"


def toggle(y, active, index):
    if (
        y.shape != active.shape
        or active.dtype != bool
        or index < 0
        or index >= y.shape[1]
        or active[:, index].any()
    ):
        raise ValueError("expected an absent context station")
    early = np.where(active, y, np.nan)
    without = y.copy()
    without[:, index] = np.nan
    plus = early.copy()
    plus[:, index] = y[:, index]
    return dict(dense=y, early=early, without=without, plus=plus)


def run(h, pilot):
    network = h / "network20-ba07284"
    early = h / "mast-sparse-f27be6d/early.npz"
    trees = h / "corridor-trees-304f6f7/trees.npz"
    width = h / "network-width-1fbb78a/year.npz"
    if list(
        map(
            digest,
            (network / "archive-mask.npz", network / "context-2020.npz", early, trees, width),
        )
    ) != [NETWORK_MASK, NETWORK, EARLY, TREES, WIDTH]:
        raise ValueError("changed station mask or control")
    dense = load(h, "development", 2020)
    gp, ids, when, _, _, z, _ = setup(h)
    mask, first, rows, sites, fields, y, *_ = inputs(h.parent, network, gp, pilot)
    np.testing.assert_array_equal(ids, sites)
    np.testing.assert_array_equal(dense["ending"], when)
    np.testing.assert_array_equal(dense["ids"], ids)
    count = 24 if pilot else len(when)
    times = when[:count]
    np.testing.assert_array_equal(times, np.datetime64("2020-01-01T01") + rows[:count])
    (col,) = np.flatnonzero(mask["context"] == "EBK")
    network_cases = toggle(y[:count], mask["active"][first[:count]], col)
    values = {}
    with np.load(trees) as t, np.load(early) as prior, np.load(width) as raw:
        for a in (prior, t, raw):
            np.testing.assert_array_equal(ids, a["ids"])
        np.testing.assert_array_equal(prior["ending"], when)
        np.testing.assert_array_equal(raw["ending_utc"][:count], times)
        for key, reports in network_cases.items():
            n = reports.shape[1]
            v = np.array(
                [
                    gp.predict(gp.condition(f[:n], obs, "observed"), f[n:])[0]
                    for f, obs in zip(fields[:count], reports, strict=True)
                ]
            )
            if key in ("dense", "early"):
                source = "dated" if key == "dense" else "early"
                np.testing.assert_allclose(v, raw[source][:count, 0], atol=1e-8, rtol=0)
            altered = z[:count].copy()
            altered[..., 0] = v
            speed = np.full_like(v, np.nan)
            for q, (_, hold) in enumerate(blocks(when), 1):
                ix = hold[:count]
                if ix.any():
                    speed[ix] = evaluate((t[f"q{q}_offset"], t[f"q{q}_trees"]), altered[ix])
            if not np.isfinite(speed).all():
                raise ValueError("unassigned quarter")
            if key in ("dense", "early"):
                ref = dense if key == "dense" else prior
                np.testing.assert_array_equal(speed, ref["original"][:count, :, 0])
            values[key] = speed
            print(key, "hours", len(v), "reports", np.isfinite(reports[:, col]).sum(), flush=True)
    for key, ref in [("without", "dense"), ("plus", "early")]:
        absent = ~np.isfinite(y[:count, col])
        np.testing.assert_array_equal(values[key][absent], values[ref][absent])
    if not pilot:
        with np.load("pilot.npz") as p:
            np.testing.assert_array_equal(p["ids"], ids)
            np.testing.assert_array_equal(p["ending"], times[:24])
            for k, v in values.items():
                np.testing.assert_array_equal(p[k], v[:24])
        errors = pd.DataFrame(dict(site=ids))
        obs = dense["obs"]
        for k, speed in values.items():
            errors[k] = speed.mean(0)
            errors[k + "_mae"] = np.nanmean(abs(speed - obs), 0)
            errors[k + "_bias"] = np.nanmean(speed - obs, 0)
        errors.to_csv("sites.csv", index=False, mode="x")
    save(Path("pilot.npz" if pilot else "year.npz"), ids=ids, ending=times, **values)


if __name__ == "__main__":
    if sys.argv[2] not in ("pilot", "year"):
        raise ValueError("expected pilot or year")
    run(Path(sys.argv[1]), sys.argv[2] == "pilot")
