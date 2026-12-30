"""Test local wind representativeness with a fixed 5 by 5 Swiss grid stencil."""

from datetime import datetime
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import inspect
from .daily import sealed
from .edges import binding, product
from .holdout import SOURCE
from .operational import locate
from .produce import START, HOUR, digest
from .replay import save
from .retain_holdout import HICAR

COORDS = "ddbc1eb906791402d6f9bdfb7825f37767364e3312f8a716c5d41167e16acc14"
DY, DX = np.indices((5, 5)).reshape(2, -1) - 2
INNER = (abs(DX) <= 1) & (abs(DY) <= 1)
CENTRE = 12


def cells(x, y, e, n):
    if not np.all(np.diff(x) == 250) or not np.all(np.diff(y) == 250):
        raise ValueError("expected increasing LV95 axes")
    i, _ = locate(x, e)
    j, _ = locate(y, n)
    jj, ii = j[:, None] + DY, i[:, None] + DX
    if not ((0 <= jj) & (jj < len(y)) & (0 <= ii) & (ii < len(x))).all():
        raise ValueError("stencil crosses boundary")
    return jj, ii


def weights(x, y, e, n, tpi, target):
    """Alternative observation operators. No station wind enters these weights."""
    if (
        x.shape != (len(e), 25)
        or y.shape != x.shape
        or tpi.shape != x.shape
        or not np.isfinite(x + y + tpi).all()
        or not np.isfinite(target).all()
    ):
        raise ValueError("incomplete terrain")
    dx, dy = x - e[:, None], y - n[:, None]
    bilinear = (1 - abs(dx) / 250).clip(min=0) * (1 - abs(dy) / 250).clip(min=0)
    np.testing.assert_allclose(bilinear.sum(1), 1, atol=1e-12, rtol=0)
    # Minimum absolute 2 km TPI mismatch in the central 3x3, with distance as tie-break.
    error = np.where(INNER, abs(tpi - target[:, None]), np.inf)
    idx = np.lexsort((np.hypot(dx, dy), error), axis=1)[:, 0]
    out = np.eye(25)
    return dict(nearest=out[np.full(len(e), CENTRE)], bilinear=bilinear, terrain=out[idx])


def extract(root, dates):
    if not 1 <= len(dates) <= 10 or len(set(dates)) != len(dates):
        raise ValueError("use distinct dates within a pilot")
    sample = sealed(root / "holdout_27e992e/2019/01/20190101T00", "sample")
    if digest(sample) != COORDS:
        raise ValueError("unexpected reference")
    with np.load(sample) as d:
        stations = {k: d[k] for k in ["ids", "e", "n", "tpi"]}
    data = []
    hashes = []
    times = []
    for date in dates:
        day = datetime.strptime(date, "%Y-%m-%d")
        path = product(root / "pilot_27e992e", day)
        binding(path, day)
        m, ident = inspect(path)
        if (
            ident[:2] != (SOURCE, HICAR)
            or m["hours"] != 24
            or m["first_hour"] != 1 + (day - START) // HOUR
            or m["kind"] != "historical_mlwind"
            or m.get("forcing") != "direct"
        ):
            raise ValueError("unverified analysis")
        with nc.Dataset(path) as f:
            x, y = field(f["x"]), field(f["y"])
            j, i = cells(x, y, stations["e"], stations["n"])
            if f.epsg != 2056 or not (field(f["station_support"])[j, i] == 1).all():
                raise ValueError("outside station support")
            if data:
                np.testing.assert_array_equal(x[i], stations["x"])
                np.testing.assert_array_equal(y[j], stations["y"])
            else:
                stations.update(x=x[i], y=y[j])
            wind = np.stack(
                [
                    np.stack([field(f[k], h)[j, i] for k in ("speed", "u", "v")], axis=-1)
                    for h in range(24)
                ]
            )
            if not np.isfinite(wind).all() or np.any(
                np.hypot(wind[..., 1], wind[..., 2]) > wind[..., 0] + 2e-5
            ):
                raise ValueError("invalid hourly winds")
            data.append(wind)
            times.extend(np.datetime64(day, "h") + np.arange(1, 25))
            hashes.append(path.with_suffix(".nc.ready").read_text().strip())
            print(date, wind.shape, hashes[-1], flush=True)
    save(
        Path("sample.npz"),
        **stations,
        wind=np.concatenate(data),
        ending_utc=np.asarray(times),
        products=np.asarray(hashes),
    )


def bounds(y, speed):
    if speed.shape[:-1] != y.shape or not np.isfinite(speed).all() or speed.min() < 0:
        raise ValueError("invalid neighbourhood")
    lower, upper = speed.min(-1), speed.max(-1)
    valid = np.isfinite(y)
    active = valid.any(0)
    event = valid & (y > 8)
    site_wind = np.where(valid[..., None], speed, np.nan)[:, active]
    means = np.nanmean(site_wind, axis=0, dtype=float)
    obs = np.nanmean(y[:, active], axis=0, dtype=float)
    return dict(
        pairs=valid.sum(),
        below=(valid & (y < lower)).sum(),
        above=(valid & (y > upper)).sum(),
        strong=event.sum(),
        unresolved=(event & (upper <= 8)).sum(),
        too_weak=(event & (upper < y)).sum(),
        sites=active.sum(),
        mean_low=(obs < means.min(1)).sum(),
        mean_high=(obs > means.max(1)).sum(),
    )


if __name__ == "__main__":
    extract(Path(sys.argv[1]), sys.argv[2:])
