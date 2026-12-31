"""Separate the effect of which stations verify a forecast from which stations inform it."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .corridor_history_effect import YEARS, calendar_rows
from .dense_score import speed_metrics
from .network_change import OUTPUTS
from .season_budget import read

PANEL = "30b76b6716309e68c5aa919cebd19f755e5ba9acc3b4900cd1ae1391df81a3c4"


def support(obs, historical):
    """Require 90% joint coverage over the common calendar, separately for every mask."""
    if obs.shape != historical.shape or historical.dtype != bool or obs.ndim != 2:
        raise ValueError("misaligned availability")
    valid = np.isfinite(obs) & historical
    return valid & (valid.mean(0) >= 0.90)


def decompose(first_early, first_dated, last_early, last_dated):
    """Average changes over the two possible orders of a 2x2 comparison."""
    verify = ((last_early - first_early) + (last_dated - first_dated)) / 2
    condition = ((first_dated - first_early) + (last_dated - last_early)) / 2
    total = last_dated - first_early
    np.testing.assert_allclose(total, verify + condition, atol=1e-12, rtol=0)
    return dict(verification=verify, conditioning=condition, total=total)


def load(h, panel, year, ix):
    folder = "development" if year == 2020 else "transfer"
    p = read(h / f"corridor-{folder}-8893511/predictions-{year}.npz", PREDICTIONS[year])
    sites = pd.Index(p["ids"]).get_indexer(panel["ids"])
    if sites.min() < 0:
        raise ValueError("missing SwissMetNet target")
    t = panel["ending_utc"][ix]
    rows = np.searchsorted(p["ending"], t)
    np.testing.assert_array_equal(p["ending"][rows], t)
    sel = np.ix_(rows, sites)
    obs = p["obs"][sel]
    raw = panel["speed"][ix]
    np.testing.assert_array_equal(obs, np.where(raw > 0, raw, np.nan))
    models = {k: p[k][sel] for k in ("mlwind", "blend", "rea")}
    models["dated"] = p["directional"][sel]
    if year == 2020:
        models["hicar"] = p["hicar"][sel]
    else:
        extra = read(h / f"network-calibration-d958877/{year}.npz", OUTPUTS[year])
        for k in ("ids", "ending"):
            np.testing.assert_array_equal(extra[k], p[k])
        for k, v in models.items():
            np.testing.assert_array_equal(extra[k][sel], v)
        models.update({k: extra[k][sel] for k in ("early", "fixed")})
    return obs, raw, models


def scores(obs, models, mask):
    sites = mask.any(0)
    if not sites.any() or not np.isfinite(obs[mask]).all():
        raise ValueError("no common verification")
    y = np.where(mask, obs, np.nan)[:, sites]
    return {
        k: dict(
            sites=sites.sum(),
            observed=np.nanmean(y, 0, dtype=float).mean(),
            strong=(y > 8).sum(),
            **speed_metrics(y, v[:, sites]),
        )
        for k, v in models.items()
    }


def run(h, mode):
    if mode not in ("pilot", "archive"):
        raise ValueError("expected pilot or archive")
    panel = read(h / "holdout-panel-a04ade0/archive/panel.npz", PANEL)
    dev = read(h / "corridor-development-8893511/predictions-2020.npz", PREDICTIONS[2020])
    ix = {year: calendar_rows(panel["ending_utc"], dev["ending"], int(year)) for year in YEARS}
    masks = {k: panel["speed"][rows] > 0 for k, rows in ix.items()}
    results, contrasts = [], []
    for year in [2019] if mode == "pilot" else [2019, 2020, 2023]:
        obs, raw, models = load(h, panel, year, ix[year])
        first = support(obs, masks[2005])
        last = support(obs, masks[2024])
        tests = {
            "2005": first,
            "2024": last,
            "intersection": first & last,
            "reference": np.isfinite(obs),
            "with_zero": np.isfinite(raw),
        }
        if mode == "archive":
            tests.update({str(k): support(obs, v) for k, v in masks.items()})
        entries = {}
        for key, mask in tests.items():
            y = raw if key == "with_zero" else obs
            entries[key] = scores(y, models, mask)
            names = " ".join(panel["ids"][mask.any(0)])
            for model, row in entries[key].items():
                results.append(dict(weather=year, panel=key, ids=names, method=model, **row))
        if year != 2020:
            for metric in ("mae", "mean_error", "bias"):
                cells = [
                    entries[key][method][metric]
                    for key in ("2005", "2024")
                    for method in ("early", "dated")
                ]
                contrasts.append(dict(weather=year, metric=metric, **decompose(*cells)))
    df = pd.DataFrame(results)
    if mode == "archive":
        prior = pd.read_csv("../pilot/scores.csv", dtype={"panel": str})
        replay = df[(df.weather == 2019) & df.panel.isin(prior.panel)].reset_index(drop=True)
        pd.testing.assert_frame_equal(replay, prior, atol=1e-10, rtol=0)
    df.to_csv("scores.csv", index=False)
    changes = pd.DataFrame(contrasts)
    changes.to_csv("effects.csv", index=False)
    print(changes.round(5).to_string(index=False))
    use = df.panel.isin(["2005", "2024", "intersection"]) & df.method.isin(["dated", "early"])
    print(
        df.loc[
            use,
            ["weather", "panel", "method", "sites", "n", "observed", "strong", "mae", "mean_error"],
        ]
        .round(4)
        .to_string(index=False)
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
