"""Matched calendar-day samples, including both days of the January spin-up."""

from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np
from preprocessing.hicarprep.rotation import hicar_grid_rotation, grid_to_earth_wind

from .daily_product import sample_cycle, validate
from .produce import digest, period
from .replay import save


def hicar_segments(start):
    """January 2020 spin-up began at 00 UTC on 30 December 2019."""
    if start != datetime(start.year, start.month, start.day):
        raise ValueError("expected midnight")
    if start in (datetime(2019, 12, 30), datetime(2019, 12, 31)):
        return "2020-01", 2 * (start.day - 30), True
    if start.year != 2020:
        raise ValueError("unavailable archive")
    return start.strftime("%Y-%m"), 4 + (start.day - 1) * 2, False


WIND_FIELDS = ("wind_speed_10m_mean_1h", "u10m_mean_1h", "v10m_mean_1h")


def segment_rows(t, first, cold, fields):
    """Validate the initialization slot separately from the twelve ending hours."""
    np.testing.assert_array_equal(t, np.arange(first if cold else first + 1, first + 13))
    if cold and not all(np.ma.getmaskarray(fields[k][0]).all() for k in WIND_FIELDS):
        raise ValueError("expected empty initial wind averages")
    return np.arange(int(cold), len(t))


def hicar_day(grid, ends, cols):
    from analysis.wind2020.extract import hfile, hours

    start = ends[0] - timedelta(hours=1)
    if len(ends) != 24 or list(ends) != period(start, 24)[1:]:
        raise ValueError("expected one complete UTC day")
    month, segment, spinup = hicar_segments(start)
    loc = grid["loc"][0, cols]
    output = np.empty((24, 3, len(loc)))
    signatures = []
    file_hashes = []
    for part in range(2):
        path = hfile(month, segment + part)
        info = path.with_name("segment.json")
        meta = json.loads(info.read_text())
        archive = json.loads(path.with_name("archive.json").read_text())
        record = archive["files"][path.name]
        sha = digest(info)
        t0 = start + timedelta(hours=12 * part)
        cold = segment + part == 0
        if (
            meta["hicar_commit"] != os.environ["HICAR_COMMIT"]
            or meta["status"] != "complete"
            or meta["start"] != t0.isoformat()
            or meta["end"] != (t0 + timedelta(hours=12)).isoformat()
            or meta["output_times"] != 12 + int(cold)
            or archive["options"]["segment_report_sha256"] != sha
            or record["archive_sha256"] != digest(path)
            or record["archive_bytes"] != path.stat().st_size
        ):
            raise ValueError("invalid HICAR archive or segment")
        signatures.append(sha)
        file_hashes.append(record["archive_sha256"])
        with nc.Dataset(path) as f:
            t = hours(f["time"][:], f["time"].units)
            first = (t0 - datetime(2020, 1, 1)) // timedelta(hours=1)
            rows = segment_rows(t, first, cold, f)
            lat, lon = [np.asarray(f[k][:].squeeze()) for k in ("lat", "lon")]
            for k, v in [("lat", lat), ("lon", lon)]:
                np.testing.assert_allclose(grid[k], v, atol=5e-5, rtol=0)
            angles = [v.ravel()[loc][None] for v in hicar_grid_rotation(lat, lon, dx_m=200)]
            for h, row in enumerate(rows, start=12 * part):
                target = (ends[h] - datetime(2020, 1, 1)) // timedelta(hours=1)
                if t[row] != target:
                    raise ValueError("wrong HICAR ending hour")
                for j, key in enumerate(WIND_FIELDS):
                    v = f[key][row].squeeze()
                    if v.shape != lat.shape or np.ma.is_masked(v.ravel()[loc]):
                        raise ValueError("missing HICAR sample")
                    output[h, j] = v.ravel()[loc]
                u, v = grid_to_earth_wind(output[h, 1][None], output[h, 2][None], *angles)
                output[h, 1:] = u[0], v[0]
        print("HICAR segment", part, path.name, flush=True)
    if not np.isfinite(output).all() or (output[:, 0] < 0).any():
        raise ValueError("invalid HICAR")
    # Each of the three packed fields can carry 0.005 m/s quantization error.
    if np.max(np.hypot(output[:, 1], output[:, 2]) - output[:, 0]) > 0.015:
        raise ValueError("incompatible HICAR speed and vector")
    return dict(
        hicar=output[:, 0],
        hicar_u=output[:, 1],
        hicar_v=output[:, 2],
        segments=signatures,
        archives=file_hashes,
        spinup=spinup,
        hicar_commit=os.environ["HICAR_COMMIT"],
    )


def run(root, date):
    ends = period(date, 24)[1:]
    if date not in [
        datetime(2019, 12, 30),
        datetime(2019, 12, 31),
        datetime(2020, 1, 14),
        datetime(2020, 2, 11),
        datetime(2020, 7, 15),
    ]:
        raise ValueError("expected planned comparison day")
    grid_path = root / "sek2020_v1/grid.npz"
    ids = np.array(os.environ["TEST_SITES"].split(","))
    if len(ids) != 48 or len(set(ids)) != 48:
        raise ValueError("expected 48 distinct holdouts")
    cycle = os.getenv("CYCLE_JOB")
    block = os.getenv("BLOCK_JOB")
    with np.load(grid_path) as grid:
        excluded = grid["sites"]
        cols = np.flatnonzero(np.isin(excluded, ids))
        np.testing.assert_array_equal(excluded[cols], ids)
        coords = dict(
            ids=ids,
            excluded=excluded,
            e=grid["sx"][cols],
            n=grid["sy"][cols],
            grid_sha=digest(grid_path),
            ending_utc=np.array(ends, dtype="datetime64[s]"),
        )
        if not cycle:
            data = hicar_day(grid, ends, cols)
        else:
            folder = root / "data" / ("cycle-" + cycle)
            data, posterior = sample_cycle(folder, coords, coords["ending_utc"])
            data["posterior_sha"] = digest(posterior)
            with np.load(posterior) as p:
                data.update(
                    context_count=p["context_count"],
                    station_sha=p["inputs"][1],
                    model_sha=p["inputs"][2],
                )
            if block:
                extra, _, sha = validate(
                    root / "hybrid" / ("block-" + block),
                    None,
                    posterior,
                    coords,
                    coords["ending_utc"],
                    None,
                )
                data.update(extra, product_sha=sha)
    save(Path("sample.npz"), **coords, **data)
    print("sample", date, digest(Path("sample.npz")))


if __name__ == "__main__":
    run(Path(sys.argv[1]), datetime.fromisoformat(sys.argv[2]))
