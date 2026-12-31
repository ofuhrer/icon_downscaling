"""Hold weather fixed and isolate the effects of missing station reports on speed limits."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .annual import sampling_weights
from .conditional import correct
from .corridor_events import PREDICTIONS
from .daily import sealed
from .envelope import ANNUAL, envelope
from .flow_inputs import POINTS
from .holdout import MODEL
from .interval_transfer import evaluate
from .network_change import read
from .network_transfer import REFERENCE, check_moments
from .point_year import selection
from .portable import Frozen
from .produce import digest
from .variance import intervals

CASES = ("dated", "early", "fixed", "without")


def loss(obs, low, high):
    if (
        low.shape != obs.shape
        or high.shape != obs.shape
        or not np.isfinite(low + high).all()
        or np.any((low < 0) | (high < low))
        or np.isinf(obs).any()
    ):
        raise ValueError("invalid bounds")
    ok = np.isfinite(obs)
    under = np.maximum(low - obs, 0)
    over = np.maximum(obs - high, 0)
    fields = dict(
        coverage=(under + over) == 0,
        width=high - low,
        score=high - low + 20 * (under + over),
        upper_miss=over > 0,
    )
    return {k: np.where(ok, v, np.nan) for k, v in fields.items()}


def resample(delta, valid, spatial, temporal):
    """Pooled report contrasts, keeping each site's gaps and the two 2023 omissions."""
    if (
        delta.shape != valid.shape
        or valid.dtype != bool
        or not np.isfinite(delta[valid]).all()
        or not valid.any()
    ):
        raise ValueError("unpaired observations")
    if (
        delta.shape[1] != spatial.shape[1]
        or len(temporal) != len(spatial)
        or len(delta) not in (temporal.shape[1] * 24, temporal.shape[1] * 24 - 2)
    ):
        raise ValueError("wrong sampling frame")

    def totals(x):
        padded = np.zeros((temporal.shape[1] * 24, delta.shape[1]))
        padded[: len(delta)] = x
        byday = padded.reshape(temporal.shape[1], 24, -1).sum(1)
        return ((temporal @ byday) * spatial).sum(1)

    count = totals(valid)
    if np.any(count <= 0):
        raise ValueError("empty sample")
    draws = totals(np.where(valid, delta, 0)) / count
    lo, hi = np.quantile(draws, [0.025, 0.975])
    return dict(change=delta[valid].mean(), low=lo, high=hi)


def bounds(gp, table, raw, tpi, speed, mu, sd, directional):
    np.testing.assert_allclose(gp.moments(mu, sd)[0], speed, atol=1e-8, rtol=0)
    dist = correct(table, speed, raw, tpi, mu, sd)
    centre = gp.moments(*dist)[0]
    low, high = envelope(*intervals(gp, *dist), centre, directional)
    return low, high, centre


def check_source(h, folder, year, mode):
    src = sealed(folder, str(year))
    ref = sealed(h / "net-transfer-6036343", str(year))
    if digest(ref) != REFERENCE[year]:
        raise ValueError("unexpected network reference")
    with np.load(src) as f, np.load(ref) as prior:
        np.testing.assert_array_equal(f["members"], prior["members"])
        if f["reference"] != POINTS[year][1]:
            raise ValueError("changed reference")
        replay = dict(f)
        check_moments(prior, f["ids"], f["ending"], replay)
    t = np.arange(f"{year}-01-01T01", f"{year + 1}-01-01T01", dtype="datetime64[h]")
    ix = np.concatenate(selection(t, mode, year))
    np.testing.assert_array_equal(t[ix], replay["ending"])
    return ix, replay


def assess(h, folder, year, mode, gp, table):
    ix, d = check_source(h, folder, year, mode)
    point, good, models = read(h, year)
    path = h / f"corridor-transfer-8893511/predictions-{year}.npz"
    if digest(path) != PREDICTIONS[year]:
        raise ValueError("changed directional controls")
    obs = np.where(good[ix], point["obs"][ix], np.nan)
    with np.load(path) as a:
        np.testing.assert_array_equal(point["ids"], a["ids"])
        np.testing.assert_array_equal(a["ending"][ix], d["ending"])
        np.testing.assert_array_equal(a["obs"][ix], obs)
        np.testing.assert_array_equal(a["directional"][ix], models["dated"][ix])
        expanded = a["expanded"][ix]
    np.testing.assert_array_equal(d["ids"], point["ids"])
    np.testing.assert_array_equal(point["ending_utc"][ix], d["ending"])
    np.testing.assert_array_equal(point["dated_count"][ix], d["dated_n"])
    for k, v in zip(("lower", "upper"), intervals(gp, d["dated_mu"], d["dated_sd"]), strict=True):
        np.testing.assert_allclose(point[k][ix], v, atol=1e-8, rtol=0)
    tpi, raw = point["tpi"], point["station_rea"][ix]
    actual = good[ix]
    strong = actual & (obs > 8)
    masks = dict(
        all=actual,
        strong=strong,
        high=actual & (tpi > 50),
        valley=actual & (tpi < -50),
        high_strong=strong & (tpi > 50),
        valley_strong=strong & (tpi < -50),
    )
    masks.update({k: actual & (point["ids"] == k) for k in point["ids"]})
    rows = []
    paired = []
    if mode == "year":
        s, t, _ = sampling_weights(point["e"], point["n"], 365, 5000, year)
    for name in CASES:
        mu, sd = d[name + "_mu"], d[name + "_sd"]
        lo, hi, centre = bounds(gp, table, raw, tpi, d[name], mu, sd, models[name][ix])
        if name == "dated":
            np.testing.assert_allclose(centre, expanded, rtol=1e-6, atol=1e-7)
        v = loss(obs, lo, hi)
        if name == "dated":
            base = v
            original_hi = hi
        for group, use in masks.items():
            if not use.any():
                continue
            rows.append(
                dict(
                    year=year,
                    method=name,
                    group=group,
                    station_min=d[name + "_n"].min(),
                    station_max=d[name + "_n"].max(),
                    sites=use.any(0).sum(),
                    mean_upper=hi[use].mean(),
                    lost=((obs <= original_hi) & (obs > hi) & use).sum(),
                    gained=((obs > original_hi) & (obs <= hi) & use).sum(),
                    **evaluate(obs[use], lo[use], hi[use]),
                )
            )
        if mode == "year" and name != "dated":
            for group, mask in (("all", actual), ("strong", strong)):
                for metric in ("coverage", "width", "score"):
                    paired.append(
                        dict(
                            year=year,
                            method=name,
                            metric=metric,
                            group=group,
                            **resample(v[metric] - base[metric], mask, s, t),
                        )
                    )
    return pd.DataFrame(rows), pd.DataFrame(paired)


def run(h, folder, mode):
    path = h / "mast-transfer-93be8a6/tables.npz"
    model = h / "portable-be2fa5e/frozen.npz"
    if (digest(path), digest(model)) != (ANNUAL, MODEL):
        raise ValueError("unverified model or limits")
    gp = Frozen(model)
    with np.load(path) as p:
        table = p["expanded"]
    frames = [assess(h, folder, y, mode, gp, table) for y in (2019, 2023)]
    report = pd.concat([x[0] for x in frames], ignore_index=True)
    report.to_csv("limits.csv", index=False, mode="x")
    if mode == "year":
        pd.concat([x[1] for x in frames], ignore_index=True).to_csv(
            "changes.csv", index=False, mode="x"
        )
    print(
        report[report.group.isin(["all", "strong"])][
            ["year", "method", "group", "count", "coverage", "width", "score", "high"]
        ]
        .round(4)
        .to_string(index=False)
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
