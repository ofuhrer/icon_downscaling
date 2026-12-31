"""Compare asymmetric residual quantiles with the frozen moment fit at held-out sites."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.ndimage import map_coordinates
from scipy.special import ndtr

from .additional_score import EXTRA, combine
from .annual import paired_changes
from .conditional import HOUR, PRIOR, SHAPE, blocks, coordinates, correct
from .conditional_score import validate_training
from .conditional_transfer import CASES
from .daily import sealed
from .envelope import ANNUAL, EXPANDED
from .exceedance import point_fields, verify
from .interval_transfer import evaluate
from .mast_transfer import guard
from .network_spread import PLAN
from .produce import digest
from .reference_scores import checked
from .replay import save
from .variance import intervals
from .valley_exposure import ARCHIVE

EDGES = np.linspace(-6, 6, 481)


def histogram(data, keep):
    """Trilinear mass on the frozen predictor lattice, with 0.025 residual bins."""
    y = data["residual"]
    if keep.shape != (len(y),) or keep.dtype != bool or not keep.any():
        raise ValueError("empty or invalid fit window")
    valid = np.isfinite(y) & keep[:, None]
    if not valid.any() or not np.array_equal(valid, np.isfinite(data["mean"]) & keep[:, None]):
        raise ValueError("inconsistent residual sample")
    pos = coordinates(
        data["mean"][valid], data["raw"][valid], np.broadcast_to(data["tpi"], y.shape)[valid]
    )
    left = np.minimum(pos.astype(int), np.array(SHAPE)[:, None] - 2)
    frac = pos - left
    bins = len(EDGES) - 1
    which = np.clip(np.searchsorted(EDGES, y[valid], side="right") - 1, 0, bins - 1)
    counts = np.zeros((np.prod(SHAPE), bins))
    for corner in np.ndindex(2, 2, 2):
        bit = np.array(corner)[:, None]
        w = np.prod(np.where(bit, frac, 1 - frac), 0)
        node = np.ravel_multi_index(left + bit, SHAPE)
        counts += np.bincount(node * bins + which, weights=w, minlength=counts.size).reshape(
            counts.shape
        )
    np.testing.assert_allclose(counts.sum(), valid.sum(), atol=1e-6, rtol=0)
    return counts


def limits(counts):
    """Piecewise linear inversion of a regularized empirical CDF per lattice node."""
    if (
        counts.shape != (np.prod(SHAPE), len(EDGES) - 1)
        or not np.isfinite(counts).all()
        or (counts < 0).any()
    ):
        raise ValueError("invalid residual histogram")
    prior = ndtr(EDGES)
    prior[0], prior[-1] = 0, 1
    cdf = (np.c_[np.zeros(len(counts)), counts.cumsum(1)] + PRIOR * prior) / (
        counts.sum(1)[:, None] + PRIOR
    )
    if not (np.diff(cdf, axis=1) >= -1e-12).all():
        raise ValueError("nonmonotone residual distribution")
    return np.stack([np.interp([0.05, 0.95], row, EDGES) for row in cdf]).T.reshape(2, *SHAPE)


def predict(gp, tab, mean, raw, tpi, mu, sd):
    if (
        tab.shape != (2, *SHAPE)
        or not np.isfinite(tab).all()
        or (tab[0] >= tab[1]).any()
        or mu.shape != mean.shape
        or sd.shape != mu.shape
        or not np.isfinite(mu + sd).all()
        or (sd <= 0).any()
    ):
        raise ValueError("invalid quantile predictor")
    pos = coordinates(mean, raw, tpi)
    z = np.stack([map_coordinates(q, pos, order=1, mode="nearest") for q in tab])
    out = gp.a / (gp.c + np.exp(-gp.b * (mu + z * sd)))
    if not (out[0] < out[1]).all():
        raise ValueError("crossed bounds")
    return out


def inputs(h, year):
    data, gp = validate_training(h)
    extra = h / "extra-689e7db/extra.npz"
    plan = h / "quality-747e56d/plan-2020.npz"
    archive = h.parent / "sek2020/annual-context.npz"
    if (digest(extra), digest(plan), digest(archive)) != (EXTRA, PLAN, ARCHIVE["annual-context"]):
        raise ValueError("wrong training sites")
    with np.load(extra) as x, np.load(plan) as p, np.load(archive) as a:
        full = combine(data, x)
        ids = x["ids"]
        np.testing.assert_array_equal(p["context"], data["context"])
        guard(data["ids"], data["context"], ids, a["ids"])
    if year == 2020:
        obs, tpi, mean, mu, sd, raw, meta = point_fields(h, gp, year)
        test, e, n, rows, _ = meta
        obs, mean, mu, sd, raw, rows = (v[:-2] for v in (obs, mean, mu, sd, raw, rows))
        np.testing.assert_array_equal(data["ending"], np.datetime64("2020-01-01T01") + rows * HOUR)
        folds = [(f"q{i}", tr, te) for i, (tr, te) in enumerate(blocks(data["ending"]), 1)]
        ref, sha = h / "extra-check-958211d/tables.npz", EXPANDED
    else:
        package, folder, expected, *_ = CASES[year]
        if digest(sealed(h / folder, "sample")) != expected:
            raise ValueError("wrong test data")
        d, _, good = checked(h.parent, h / package / "inputs.npz", h / folder, "year", year)
        test, e, n = d["ids"], d["e"], d["n"]
        guard(test, data["context"], ids, d["excluded"])
        obs = np.where(good, d["obs"], np.nan)
        mean, raw, tpi = d["dated"], d["station_rea"], d["tpi"]
        mu, sd = verify(gp, mean, d["lower"], d["upper"])
        rows = (d["ending_utc"] - np.datetime64(f"{year}-01-01T01")) // HOUR
        starts = data["ending"] - HOUR
        tr = (starts >= np.datetime64("2020-01-08")) & (starts < np.datetime64("2020-12-31T22"))
        if tr.sum() != 8590:
            raise ValueError("wrong transfer window")
        folds = [("expanded", tr, np.ones(len(rows), bool))]
        ref, sha = h / "mast-transfer-93be8a6/tables.npz", ANNUAL
    np.testing.assert_array_equal(test, data["ids"])
    if digest(ref) != sha:
        raise ValueError("wrong control")
    return gp, full, folds, ref, (mean, raw, tpi, mu, sd), (obs, e, n, rows)


def compare(h, year, pilot=False):
    gp, full, folds, ref, features, target = inputs(h, year)
    obs, e, n, rows = target
    tpi = features[2]
    if pilot and year != 2020:
        raise ValueError("only pilot on development data")
    tables = {}
    control = np.full((2, *obs.shape), np.nan)
    trial = np.full_like(control, np.nan)
    with np.load(ref) as base:
        for name, tr, te in folds:
            if pilot and name != "q1":
                continue
            counts = histogram(full, tr)
            np.testing.assert_allclose(
                counts.sum(1).reshape(SHAPE), base[name][2], rtol=1e-10, atol=1e-8
            )
            tables[name] = limits(counts)
            args = tuple(a if a.ndim == 1 else a[te] for a in features)
            control[:, te] = intervals(gp, *correct(base[name], *args))
            trial[:, te] = predict(gp, tables[name], *args)
            print(name, round(counts.sum()), te.sum(), flush=True)
    if pilot:
        obs = np.where(folds[0][2][:, None], obs, np.nan)
    elif year == 2020:
        path = Path("../pilot/tables.npz")
        with np.load(path) as first:
            np.testing.assert_array_equal(first["q1"], tables["q1"])
    save(Path("tables.npz"), **tables)
    # The 2020 development comparison reduced lower misses but increased upper misses.
    # Preserve the moment upper endpoint in a third, separately scored experiment.
    candidates = {"empirical": trial, "lower_only": (trial[0], control[1])}
    records = []
    for label, mask in (
        ("all", True),
        ("high", tpi > 50),
        ("valley", tpi < -50),
        ("strong", obs > 8),
    ):
        ok = np.isfinite(obs) & mask
        for method, (lo, hi) in dict(moment=control, **candidates).items():
            records.append(
                dict(year=year, group=label, method=method, **evaluate(obs[ok], lo[ok], hi[ok]))
            )
    frame = pd.DataFrame(records)
    frame.to_csv("scores.csv", mode="x", index=False)
    print(frame.round(5).to_string(index=False))
    if not pilot:

        def series(band):
            lo, hi = band
            score = hi - lo + 20 * (np.maximum(lo - obs, 0) + np.maximum(obs - hi, 0))
            result = np.full((8784 if year == 2020 else 8760, len(e)), np.nan)
            result[rows] = score
            return result

        b = series(control)
        deltas = []
        for name, band in candidates.items():
            a = series(band)
            change = paired_changes(a * 0, a, b, e, n, seed=year).iloc[[0]]
            deltas.append(change.assign(metric="interval_score", method=name))
        delta = pd.concat(deltas)
        delta.to_csv("changes.csv", index=False, mode="x")
        print(delta.round(5).to_string(index=False))


if __name__ == "__main__":
    compare(Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3:] == ["pilot"])
