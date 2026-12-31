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


def apply(table, wind, driver):
    """Change only the vector length using local REA-L mean speed."""
    if (
        wind.shape != (*driver.shape, 3)
        or not np.isfinite(wind).all()
        or np.any(wind[..., 0] < 0)
        or not np.allclose(wind[..., 0], np.hypot(wind[..., 1], wind[..., 2]), atol=2e-6, rtol=1e-6)
    ):
        raise ValueError("need a speed-only control with no prior cancellation")
    result = wind.astype(float)
    result[..., 1:] *= predict(table, driver)[..., None]
    return result


def lengths(measured, models, ground):
    """Diagnose the forecast vector norm separately from the scalar speed."""
    scalar, x, y = np.moveaxis(measured, -1, 0)
    observed = np.hypot(x, y)
    rows = []
    for group, sites in (("all", np.ones_like(ground)), ("10m", ground)):
        for selection, hours in (("all", True), ("strong", scalar > 8), ("light", scalar < 1)):
            ok = np.isfinite(observed) & sites & hours
            keep = ok.any(0)
            if not keep.any():
                continue

            def avg(z):
                if not np.isfinite(z[ok]).all():
                    raise ValueError("missing model on valid reports")
                return np.nanmean(np.where(ok, z, np.nan)[:, keep], 0)

            for name, w in models.items():
                norm = np.hypot(w[..., 1], w[..., 2])
                error = avg(norm - observed)
                rows.append(
                    dict(
                        group=group,
                        selection=selection,
                        method=name,
                        n=ok.sum(),
                        sites=keep.sum(),
                        observed=avg(observed).mean(),
                        bias=error.mean(),
                        mae_of_means=abs(error).mean(),
                        norm_mae=avg(abs(norm - observed)).mean(),
                        vector_error=avg(np.hypot(w[..., 1] - x, w[..., 2] - y)).mean(),
                    )
                )
    return rows
