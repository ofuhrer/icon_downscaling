"""Test whether model elevation distinguishes high Alpine troughs from lower valleys."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.ndimage import map_coordinates

from .conditional import PRIOR, SHAPE, coordinates, correct
from .conditional_score import changes, distributions, losses, validate_training
from .empirical_limits import inputs
from .produce import digest
from .replay import save
from .valley_exposure import ARCHIVE


def elevations(h, full, test_tpi):
    training, _ = validate_training(h)
    path = h.parent / "sek2020/annual-context.npz"
    if digest(path) != ARCHIVE["annual-context"]:
        raise ValueError("changed terrain")
    with np.load(path) as a, np.load(h / "extra-689e7db/extra.npz") as more:
        context, targets = a["context"], a["ids"]
        sites = np.r_[training["context"], more["ids"]]
        if not set(sites) <= set(context) or not set(training["ids"]) <= set(targets):
            raise ValueError("wrong site population")
        idx = pd.Index(np.r_[context, targets]).get_indexer(np.r_[sites, training["ids"]])
        np.testing.assert_array_equal(a["TOPO_TPI_2000M"][0, idx], np.r_[full["tpi"], test_tpi])
        dem = a["TOPO_DEM"][0, idx].astype(float)
        np.testing.assert_array_equal(dem[len(training["context"]) : len(sites)], more["elevation"])
    if not np.isfinite(dem).all():
        raise ValueError("missing terrain height")
    return dem[: len(sites)], dem[len(sites) :], training["ids"]


def upper_weight(elevation):
    if not np.isfinite(elevation).all():
        raise ValueError("nonfinite DEM")
    return np.clip((elevation - 1500.0) / 1000.0, 0.0, 1.0)


def fit(full, train, elevation, base):
    z = full["residual"]
    if (
        elevation.shape != (z.shape[1],)
        or train.shape != (len(z),)
        or train.dtype != bool
        or base.shape != (3, *SHAPE)
        or not np.isfinite(base).all()
    ):
        raise ValueError("incompatible altitude fit")
    use = np.isfinite(z) & train[:, None]
    if not use.any() or not np.array_equal(use, np.isfinite(full["mean"]) & train[:, None]):
        raise ValueError("wrong training mask")
    tpi = np.broadcast_to(full["tpi"], z.shape)[use]
    xyz = coordinates(full["mean"][use], full["raw"][use], tpi)
    altitude = np.broadcast_to(upper_weight(elevation), z.shape)[use]
    left = np.minimum(xyz.astype(int), np.array(SHAPE)[:, None] - 2)
    frac = xyz - left
    errors = np.clip(z[use], -4.0, 4.0)
    out = np.zeros((3, 2, *SHAPE))
    for corner in np.ndindex(2, 2, 2):
        bit = np.array(corner)[:, None]
        weight = np.prod(np.where(bit, frac, 1 - frac), 0)
        addr = np.ravel_multi_index(left + bit, SHAPE)
        for k, part in enumerate((1 - altitude, altitude)):
            w = part * weight
            for field, v in zip(out[:, k], (w * errors, w * errors * errors, w), strict=True):
                field += np.bincount(addr, weights=v, minlength=field.size).reshape(SHAPE)
    n = out[2].sum(0)
    np.testing.assert_allclose(n, base[2], rtol=1e-9, atol=1e-8)
    pooled = (out[:2].sum(1) + np.array([0, PRIOR])[:, None, None, None]) / (n + PRIOR)
    np.testing.assert_allclose(pooled, base[:2], rtol=1e-8, atol=1e-8)
    # Shrink to the pooled fit wherever one stratum has few reports.
    out[:2] = (out[:2] + PRIOR * base[:2, None]) / (out[2] + PRIOR)
    return out


def apply(table, elevation, mean, raw, tpi, mu, sd):
    if (
        table.shape != (3, 2, *SHAPE)
        or not np.isfinite(table).all()
        or (table[2] < 0).any()
        or mean.shape != mu.shape
        or sd.shape != mu.shape
        or not np.isfinite(mu + sd).all()
        or (sd <= 0).any()
    ):
        raise ValueError("invalid height calibration")
    weight = np.broadcast_to(upper_weight(elevation), mean.shape)
    grid = np.concatenate([weight[None], coordinates(mean, raw, tpi)])
    a, b = [map_coordinates(k, grid, order=1, mode="nearest") for k in table[:2]]
    if (b <= a * a).any():
        raise ValueError("invalid height variance")
    return mu + a * sd, np.sqrt(b - a * a) * sd


def run(h, year, pilot):
    gp, full, folds, ref, features, target = inputs(h, year)
    obs, e, n, rows = target
    tpi = features[2]
    dem, test, ids = elevations(h, full, tpi)
    print(
        "upper valley sites, fit and evaluation",
        ((dem >= 2000) & (full["tpi"] < -50)).sum(),
        ((test >= 2000) & (tpi < -50)).sum(),
    )
    if pilot and year != 2020:
        raise ValueError("wrong pilot year")
    tables = {}
    result = np.full((2, 2, *obs.shape), np.nan)
    used = np.zeros(len(obs), bool)
    with np.load(ref) as base:
        for key, tr, te in folds:
            if pilot and key != "q1":
                continue
            tables[key] = fit(full, tr, dem, base[key])
            args = tuple(a[te] if a.ndim == 2 else a for a in features)
            result[0][:, te] = correct(base[key], *args)
            result[1][:, te] = apply(tables[key], test, *args)
            used |= te
    if not pilot:
        if not used.all():
            raise ValueError("incomplete comparison")
        if year == 2020:
            with np.load("../pilot/tables.npz") as p:
                np.testing.assert_array_equal(p["q1"], tables["q1"])
    save(Path("tables.npz"), **tables)
    mean, raw, _, mu, sd = features
    obs = obs[used]

    def models(params):
        return distributions(gp, mean[used], raw[used], mu[used], sd[used], *params[:, used])

    base = models(result[0])
    trial = models(result[1])
    choices = dict(blend=base["blend"], pooled=base["conditional"], altitude=trial["conditional"])
    records = []
    valley = tpi < -50
    for name, group in [
        ("all", True),
        ("high", tpi > 50),
        ("valley", valley),
        ("upper", valley & (test >= 2000)),
        ("lower", valley & (test < 2000)),
        *((str(i), ids == i) for i in ids[valley]),
    ]:
        ix = group & np.isfinite(obs).any(0)
        if ix.any():
            for method, values in choices.items():
                stats = losses(obs[:, ix], tuple(x[:, ix] for x in values))
                records.append(dict(year=year, group=name, method=method, sites=ix.sum(), **stats))
    frame = pd.DataFrame(records)
    frame.to_csv("scores.csv", mode="x", index=False)
    print(
        frame[frame.group.isin(["all", "upper", "lower"])][
            [
                "group",
                "method",
                "n",
                "mae",
                "mean_error",
                "hits",
                "miss",
                "false",
                "coverage",
                "score",
            ]
        ]
        .round(4)
        .to_string(index=False)
    )
    if not pilot:
        trial["gp"] = base["conditional"]
        delta = changes(obs, trial, e, n, rows, year)
        delta["control"] = delta.control.replace({"gp": "pooled"})
        delta.to_csv("changes.csv", mode="x", index=False)
        print(
            delta[delta.control == "pooled"][["metric", "change", "low", "high"]]
            .round(5)
            .to_string(index=False)
        )


if __name__ == "__main__":
    run(Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3:] == ["pilot"])
