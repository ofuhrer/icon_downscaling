"""Bound the recoverable fraction of strong hours under arbitrary local timing errors."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .monthly_estimates import align_points
from .season_budget import THRESHOLD, groups, read
from .season_sample import MONTHLY, REPLICATION
from .strong_ranking import select_hours


def matches(events, predicted, tolerance):
    """Maximum one-to-one count on sorted hour numbers with symmetric tolerance.

    The earlier hour of an incompatible pair has no later eligible partner.
    A compatible first pair can always be used by uncrossing an optimal match.
    """
    i = j = count = 0
    while i < len(events) and j < len(predicted):
        delta = predicted[j] - events[i]
        if abs(delta) <= tolerance:
            count += 1
        if delta >= -tolerance:
            i += 1
        if delta <= tolerance:
            j += 1
    return count


def counts(ending, obs, model):
    """One site. Block matching across missing observations or unsampled intervals."""
    if (
        ending.ndim != 1
        or ending.dtype != np.dtype("datetime64[h]")
        or np.isnat(ending).any()
        or np.any(ending[1:] <= ending[:-1])
        or obs.shape != ending.shape
        or model.shape != obs.shape
    ):
        raise ValueError("misaligned hours")
    valid = np.isfinite(obs)
    if not np.isfinite(model[valid]).all():
        raise ValueError("missing speed on observed hour")
    t = ending[valid].astype(np.int64)
    # Insert more than the tolerance at gaps so no event can cross them.
    clock = t + 3 * np.r_[0, np.cumsum(np.diff(t) != 1)][: len(t)]
    y = obs[valid] > THRESHOLD
    x = model[valid] > THRESHOLD
    event = clock[y]
    forecast = clock[x]
    # Retrospective diagnostic only. Give the model the observed event count
    # at this site, preserving the order of scores and breaking ties in time order.
    ranked = select_hours(model[valid, None], np.array([len(event)]))[:, 0]
    hits = (y & x).sum()
    near = matches(event, forecast, 3)
    ceiling = min(len(event), len(forecast))
    sizes = np.diff(np.r_[0, np.flatnonzero(np.diff(event) != 1) + 1, len(event)])
    return dict(
        n=len(t),
        observed=len(event),
        predicted=len(forecast),
        hits=hits,
        false=len(forecast) - hits,
        within3=near,
        timing=near - hits,
        misplaced=ceiling - near,
        deficit=len(event) - ceiling,
        ranked_hits=(y & ranked).sum(),
        ranked_within3=matches(event, clock[ranked], 3),
        sustained=sizes[sizes >= 6].sum(),
    )


def evaluate(data, tpi, methods, period):
    rows = []
    for site, name in enumerate(data["ids"]):
        for method in methods:
            value = data[method]
            speed = value[..., 0] if value.ndim == 3 else value
            result = counts(data["ending"], data["obs"][:, site], speed[:, site])
            rows.append(dict(period=period, site=name, method=method, **result))
    sites = pd.DataFrame(rows)
    masks = groups(tpi)
    masks["pair"] = np.isin(data["ids"], ["VSMAD", "SLFFLU"])
    masks["other_valley"] = masks["valley"] & ~masks["pair"]
    totals = []
    for group, mask in masks.items():
        part = sites[sites.site.isin(data["ids"][mask])]
        totals.append(
            part.groupby(["period", "method"], as_index=False)
            .sum(numeric_only=True)
            .assign(group=group)
        )
    return sites, pd.concat(totals)


def annual(h):
    frames = []
    for year in (2019, 2020, 2023):
        tag = "development" if year == 2020 else "transfer"
        p = read(h / f"corridor-{tag}-8893511/predictions-{year}.npz", PREDICTIONS[year])
        methods = ["rea", "mlwind", "blend", "directional"]
        if year == 2020:
            methods.append("hicar")
        else:
            align_points(p, year)
        frames.append(evaluate(p, p["tpi"], methods, str(year)))
    for name, parts in zip(("sites", "totals"), zip(*frames)):
        pd.concat(parts).to_csv(f"{name}-annual.csv", index=False)


def run(h, sample, sha, year):
    p = read(h / f"corridor-transfer-8893511/predictions-{year}.npz", PREDICTIONS[year])
    align_points(p, year)
    d = read(sample, sha)
    dates = MONTHLY if year == 2019 else REPLICATION
    hours = np.array(sorted(dates), dtype="datetime64[D]")[:, None] + np.arange(1, 25).astype(
        "timedelta64[h]"
    )
    np.testing.assert_array_equal(d["ending"], hours.ravel())
    np.testing.assert_array_equal(d["ids"], p["ids"])
    ix = np.searchsorted(p["ending"], d["ending"])
    np.testing.assert_array_equal(d["ending"], p["ending"][ix])
    for a, b in (("obs", "obs"), ("directional_point", "directional"), ("mlwind", "mlwind")):
        np.testing.assert_array_equal(d[a], p[b][ix])
    point = evaluate(p, p["tpi"], ["rea", "mlwind", "blend", "directional"], "annual_point")
    grid = evaluate(
        d,
        p["tpi"],
        [
            "rea",
            "background",
            "adjusted",
            "projected",
            "grid_blend",
            "mlwind",
            "directional_point",
            "directional_cell",
        ],
        "sample",
    )
    for file, frames in zip(("sites", "totals"), zip(point, grid)):
        pd.concat(frames).to_csv(f"{file}-{year}.csv", index=False)


if __name__ == "__main__":
    if sys.argv[2:] == ["annual"]:
        annual(Path(sys.argv[1]))
    else:
        run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]))
