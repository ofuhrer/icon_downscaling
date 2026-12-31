"""Describe observed wind responses at terrain neighbours in the calibration network."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist

from .conditional import HOUR
from .corridor_exposure import controls
from .corridor_pass import terrain
from .corridor_score import setup, transfer


def nearest(train, test, count=10):
    """Standardize from the training network alone. Do not use wind to select neighbours."""
    if (
        train.ndim != 2
        or test.ndim != 2
        or train.shape[1] != test.shape[1]
        or not 0 < count <= len(train)
        or not all(np.isfinite(v).all() for v in (train, test))
    ):
        raise ValueError("invalid terrain sample")
    scale = train.std(0, dtype=float)
    if not (scale > 0).all():
        raise ValueError("constant descriptor")
    distances = cdist(test / scale, train / scale)
    return distances.argsort(axis=1, kind="stable")[:, :count]


def reports(x, y):
    if x.shape[:2] != y.shape or np.isinf(y).any():
        raise ValueError("invalid station observations")
    good = np.isfinite(y) & np.isfinite(x[..., 0])
    raw = x[..., 1]
    if not np.isfinite(raw[good]).all():
        raise ValueError("missing station weather")
    common = good & (raw >= 6) & (raw < 10)
    # Some training sites never reach 6 m/s in REA-L.
    hits = common.sum(0)

    def average(v):
        return np.divide(
            np.where(common, v, 0).sum(0, dtype=float),
            hits,
            out=np.full(len(hits), np.nan),
            where=hits > 0,
        )

    bins = {}
    for start in range(6, 10):
        use = common & (raw >= start) & (raw < start + 1)
        bins[f"reports_{start}"] = use.sum(0)
        bins[f"strong_{start}"] = (use & (y > 8)).sum(0)
    return dict(
        n=good.sum(0),
        strong=((y > 8) & good).sum(0),
        support=hits,
        events=((y > 8) & common).sum(0),
        raw=average(raw),
        speed=average(y),
        **bins,
    )


def run(h):
    gp, ids, when, x, y, z, geo = setup(h)
    meta, learn, test = terrain(h, ids, x, geo)
    with (
        np.load(h / "quality-747e56d/plan-2020.npz") as p,
        np.load(h / "extra-689e7db/extra.npz") as b,
    ):
        train_ids = np.r_[p["context"], b["ids"]]
    if set(train_ids) & set(ids) or len(np.unique(train_ids)) != x.shape[1]:
        raise ValueError("overlapping sites")
    train = (when - HOUR >= np.datetime64("2020-01-08")) & (
        when - HOUR < np.datetime64("2020-12-31T22")
    )
    if train.sum() != 8590:
        raise ValueError("wrong calibration period")
    selected = reports(x[train], y[train])
    if selected["n"].sum() != 3055433:
        raise ValueError("wrong calibration support")
    base = pd.DataFrame(dict(site=train_ids, tpi=x[0, :, 2], height=x[0, :, 4], **selected))
    base.to_csv("calibration.csv", index=False)
    rows = []
    for key in ("original", "opposite"):
        a, b = [np.column_stack([v[0, :, 2:5], t[key]]) for v, t in ((x, learn), (z, test))]
        index = nearest(a, b)
        for site, ix in zip(ids, index, strict=True):
            rows.append(base.iloc[ix].assign(target=site, features=key, rank=np.arange(1, 11)))
    pd.concat(rows).to_csv("neighbours.csv", index=False)
    rows = []
    for year in (2020, 2019, 2023):
        if year != 2020:
            when, z, _ = transfer(h, year, ids, geo, gp)
        mean, obs, _ = controls(h, year, ids, when, meta, False)
        np.testing.assert_array_equal(z[..., 0], mean.astype("f4"))
        if year == 2020:
            z, obs = z[train], obs[train]
        rows.append(pd.DataFrame(dict(site=ids, year=year, **reports(z, obs))))
    pd.concat(rows).to_csv("held.csv", index=False)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
