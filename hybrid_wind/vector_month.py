"""Prepare independent hourly vector references and station REA-L winds."""

import csv
from datetime import timedelta
import os
from pathlib import Path
import sys

import numpy as np

from .directions import retrieve, span
from .holdout import station_values
from .point_year import PLANS
from .produce import digest
from .replay import save
from .splits import axis


def aggregate(path, ids, start, hours):
    """Use exactly six ten-minute pairs at a single mast. Flag unavailable hours."""
    slots = {
        (start + timedelta(minutes=10 * i)).strftime("%Y%m%d%H%M%S"): i - 1
        for i in range(1, 6 * hours + 1)
    }
    stations = {s: j for j, s in enumerate(ids)}
    if not len(stations) == len(ids) or not stations:
        raise ValueError("duplicate or missing station")
    sensor = {}
    seen = np.zeros((hours * 6, len(ids)), bool)
    values = np.full((*seen.shape, 4), np.nan)
    with path.open() as f:
        rows = csv.reader(f, delimiter=";")
        header = [s.strip().lower() for s in next(rows)]
        site, stamp, code, speed, direction = (
            header.index(k) for k in ("nat_abbr", "termin", "station", "fkl010z0", "dkl010z0")
        )
        cols = [speed, direction, speed + 3, direction + 3]
        if header[speed + 3] != "dq" or header[direction + 3] != "dq":
            raise ValueError("missing wind quality")
        for row in rows:
            if not row:
                continue
            name = row[site]
            if name not in stations or row[stamp] not in slots:
                raise ValueError("unexpected date or station")
            i, j = slots[row[stamp]], stations[name]
            if seen[i, j] or not row[code] or sensor.setdefault(name, row[code]) != row[code]:
                raise ValueError("duplicate or changed sensor")
            seen[i, j] = True
            values[i, j] = [float(row[k]) if row[k].strip() else np.nan for k in cols]
    if len(set(sensor.values())) != len(ids) or not seen.any(axis=1).all():
        raise ValueError("missing times or invalid sensor inventory")
    s, d, qs, qd = np.moveaxis(values, -1, 0)
    valid = np.isfinite(values).all(axis=-1)
    if (
        np.isinf(values).any()
        or (valid & ((s < 0) | (s > 100) | (d < 0) | (d > 360) | (qs < 4) | (qd < 4))).any()
    ):
        raise ValueError("invalid wind or quality")
    a = np.radians(d)
    ten = np.stack([s, -s * np.sin(a), -s * np.cos(a)], axis=-1)
    counts = valid.reshape(hours, 6, len(ids)).sum(1)
    means = ten.reshape(hours, 6, len(ids), 3).mean(1)
    means[counts < 6] = np.nan
    return dict(measured=means, counts=counts, sensor=np.array([sensor[k] for k in ids]))


def predictors(ids, ends):
    from analysis.wind2020.extract import B, chunk

    x = B / "stations/x.zarr"
    names = list(chunk(x, "station"))
    times = axis(x, chunk)
    if len(names) != len(set(names)) or np.any(np.diff(times) <= 0):
        raise ValueError("invalid station or time axis")
    cols = np.array([names.index(k) for k in ids])
    wanted = (ends - np.datetime64("2020-01-01T00")) // np.timedelta64(1, "h")
    rows = np.searchsorted(times, wanted)
    np.testing.assert_array_equal(times[rows], wanted)
    u, v, speed = [
        station_values(x, "NWP_" + key + "_10M_AV", chunk, rows, cols)
        for key in ("U", "V", "WSPEED")
    ]
    if not np.isfinite(u + v + speed).all():
        raise ValueError("missing REA-L predictors")
    np.testing.assert_allclose(np.hypot(u, v), speed, rtol=1e-6, atol=1e-6)
    return dict(u=u, v=v, speed=speed)


def run(month, year=2019):
    start, hours = span(year, month)
    end = start + timedelta(hours=hours)
    ends = np.datetime64(start, "h") + np.arange(1, hours + 1) * np.timedelta64(1, "h")
    sites = os.environ["SAMPLE_SITES"]
    ids = sites.split(",")
    forecast = predictors(ids, ends)
    if "ANALYSIS_OBS_SOURCE" not in os.environ:
        retrieve(end, hours, sites, month=True)
    path = Path(os.getenv("ANALYSIS_OBS_SOURCE", ".")) / end.strftime("%Y%m%dT%H.csv")
    if not path.with_suffix(".csv.ready").is_file():
        raise ValueError("unpublished observation file")
    sample = aggregate(path, ids, start, hours)
    save(
        Path("sample.npz"),
        ids=ids,
        ending_utc=ends,
        plan_sha=PLANS[year],
        csv_sha=digest(path),
        **sample,
        **forecast,
    )
    print(
        "month, hours, complete, missing",
        month,
        hours,
        (sample["counts"] == 6).sum(),
        (sample["counts"] < 6).sum(),
    )


if __name__ == "__main__":
    run(int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 2019)
