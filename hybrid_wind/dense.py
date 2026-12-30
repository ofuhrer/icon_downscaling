"""Paired development samples on full 2020 calendar days. No operational GP grids."""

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


def hicar_day(grid, ends, cols):
    from analysis.wind2020.extract import hfile, hours

    start = ends[0] - timedelta(hours=1)
    if start.year != 2020 or start.hour != 0 or len(ends) != 24:
        raise ValueError("expected one UTC development day")
    loc = grid["loc"][0, cols]
    output = np.empty((24, 3, len(loc)))
    signatures = []
    for part in range(2):
        path = hfile(start.strftime("%Y-%m"), 4 + (start.day - 1) * 2 + part)
        info = path.with_name("segment.json")
        if json.loads(info.read_text())["hicar_commit"] != os.environ["HICAR_COMMIT"]:
            raise ValueError("wrong HICAR source")
        signatures.append(digest(info))
        with nc.Dataset(path) as f:
            t = hours(f["time"][:], f["time"].units)
            lat, lon = [np.asarray(f[k][:].squeeze()) for k in ("lat", "lon")]
            for k, v in [("lat", lat), ("lon", lon)]:
                np.testing.assert_allclose(grid[k], v, atol=5e-5, rtol=0)
            angles = [v.ravel()[loc][None] for v in hicar_grid_rotation(lat, lon, dx_m=200)]
            for h in range(12 * part, 12 * part + 12):
                target = (ends[h] - datetime(2020, 1, 1)) // timedelta(hours=1)
                (row,) = np.flatnonzero(t == target)
                for j, key in enumerate(["wind_speed_10m_mean_1h", "u10m_mean_1h", "v10m_mean_1h"]):
                    v = f[key][row].squeeze()
                    if v.shape != lat.shape or np.ma.is_masked(v.ravel()[loc]):
                        raise ValueError("missing HICAR sample")
                    output[h, j] = v.ravel()[loc]
                u, v = grid_to_earth_wind(output[h, 1][None], output[h, 2][None], *angles)
                output[h, 1:] = u[0], v[0]
        print("HICAR segment", part, path.name, flush=True)
    if not np.isfinite(output).all() or (output[:, 0] < 0).any():
        raise ValueError("invalid HICAR")
    return dict(hicar=output[:, 0], hicar_u=output[:, 1], hicar_v=output[:, 2], segments=signatures)


def run(root, date):
    ends = period(date, 24)[1:]
    if date not in [datetime(2020, 1, 14), datetime(2020, 2, 11), datetime(2020, 7, 15)]:
        raise ValueError("expected approved development case")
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
