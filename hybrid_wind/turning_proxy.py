"""Estimate the within-hour resultant fraction from off-site REA-L predictors only."""

import numpy as np
import pandas as pd

from .network_spread import PLAN
from .produce import digest
from .season_budget import read
from .valley_exposure import ARCHIVE


def symmetric(u, v, end_u, end_v):
    """Reflect the endpoint through the hourly vector, preserving its two-component mean."""
    if not all(a.shape == u.shape and np.isfinite(a).all() for a in (u, v, end_u, end_v)):
        raise ValueError("need finite matched wind components")
    s = np.hypot(u, v)
    mean_length = 0.5 * (np.hypot(end_u, end_v) + np.hypot(2 * u - end_u, 2 * v - end_v))
    r = np.divide(s, mean_length, out=np.zeros_like(s), where=mean_length > 0)
    return np.minimum(r, 1.0)


def fit(h):
    plan = read(h / "quality-747e56d/plan-2020.npz", PLAN)
    path = h.parent / "sek2020/annual-context.npz"
    if digest(path) != ARCHIVE["annual-context"]:
        raise ValueError("changed weather")
    with np.load(path) as a:
        cols = pd.Index(a["context"]).get_indexer(plan["context"])
        if min(cols) < 0 or len(set(cols)) != 121 or set(plan["context"]) & set(a["ids"]):
            raise ValueError("missing or overlapping stations")
        starts = np.datetime64("2020-01-01T00") + (a["t"] - 1).astype("timedelta64[h]")
        np.testing.assert_array_equal(
            starts, np.arange("2020-01-01T00", "2021-01-01T00", dtype="datetime64[h]")
        )
        keep = (starts >= np.datetime64("2020-01-08")) & (starts < np.datetime64("2020-12-31T22"))
        keep &= ~np.isin(
            starts.astype("datetime64[M]"), np.array(["2020-02", "2020-07"], dtype="datetime64[M]")
        )
        u, v, x, y = [
            a["NWP_" + k][np.ix_(keep, cols)].astype(float).ravel()
            for k in ("U_10M_AV", "V_10M_AV", "U_10M", "V_10M")
        ]
    s = np.hypot(u, v)
    r = symmetric(u, v, x, y)
    bins = np.minimum((4 * s).astype(int), 40)
    counts = np.bincount(bins)
    if len(counts) != 41 or min(counts) < 100:
        raise ValueError("insufficient wind speeds")
    return pd.DataFrame(
        dict(
            n=counts,
            speed=np.bincount(bins, weights=s) / counts,
            ratio=np.bincount(bins, weights=r) / counts,
        )
    )


def predict(table, speed):
    if not np.isfinite(speed).all() or np.any(speed < 0):
        raise ValueError("invalid vector magnitude")
    return np.interp(speed, np.r_[0.0, table.speed], np.r_[0.0, table.ratio])
