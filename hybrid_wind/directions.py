"""Retrieve six ten-minute SMN samples and paired HICAR fields for each case."""

from calendar import monthrange
from datetime import datetime, timedelta
import csv
import json
import os
from pathlib import Path
import subprocess
import sys

import netCDF4 as nc
import numpy as np

from preprocessing.hicarprep.rotation import hicar_grid_rotation, grid_to_earth_wind
from .replay import save


def hicar(grid, end):
    from analysis.wind2020.extract import hfile, hours

    start = end - timedelta(hours=1)
    offset = (start.day - 1) * 2 + start.hour // 12
    path = hfile(start.strftime("%Y-%m"), 4 + offset)
    info = json.loads(path.with_name("segment.json").read_text())
    if not info["hicar_commit"].startswith("0294a983"):
        raise ValueError("wrong HICAR campaign")
    with nc.Dataset(path) as f:
        t = hours(f["time"][:], f["time"].units)
        (idx,) = np.flatnonzero(t == (end - datetime(2020, 1, 1)) // timedelta(hours=1))
        loc = grid["loc"][0]
        lat, lon = (np.asarray(f[k][:].squeeze()) for k in ("lat", "lon"))
        for k, v in [("lat", lat), ("lon", lon)]:
            np.testing.assert_allclose(grid[k], v, atol=5e-5, rtol=0)
        angle = hicar_grid_rotation(lat, lon, dx_m=200)
        values = []
        for key in ("u10m_mean_1h", "v10m_mean_1h", "wind_speed_10m_mean_1h"):
            v = f[key][idx].squeeze()
            if v.shape != lat.shape:
                raise ValueError(key)
            values.append(v.ravel()[loc].filled(np.nan).astype(float))
        u, v, speed = values
        east, north = grid_to_earth_wind(u[None], v[None], *(v.ravel()[loc][None] for v in angle))
        print(path.name, end, idx, flush=True)
    return dict(east=east[0], north=north[0], speed=speed, sites=grid["sites"], end=end.isoformat())


def span(year, month):
    if year not in (2019, 2023):
        raise ValueError("unexpected verification month")
    start = datetime(year, month, 1)
    hours = monthrange(year, month)[1] * 24 - (2 if (year, month) == (2023, 12) else 0)
    return start, hours


PARTNER_CHECK = "VSMAD,SLFFLU,BUF"


def retrieve(end, hours=1, sites="", *, month=False, hourly=False):
    selection = ["--groups", "SMN", "--coordinates", "45.7,47.9,5.8,10.7"]
    if sites:
        if sites != PARTNER_CHECK and any(len(x) != 3 or not x.isalnum() for x in sites.split(",")):
            raise ValueError("invalid site list")
        selection = ["--locations", "nat_abbr," + sites]
    if hourly:
        window = end - timedelta(hours=hours)
        if (
            sites != PARTNER_CHECK
            or month
            or not (
                1 <= hours <= 48
                or (
                    window.year in (2019, 2020, 2023)
                    and window == datetime(window.year, 1, 1)
                    and end == datetime(window.year + 1, 1, 1)
                )
            )
        ):
            raise ValueError("unexpected partner window")
    elif month:
        start = end - timedelta(hours=hours)
        if (start, hours) != span(start.year, start.month) or len(set(sites.split(","))) != 19:
            raise ValueError("expected one eligible verification month")
    elif not 1 <= hours <= 48:
        raise ValueError("expected 1 to 48 complete hours")
    if end.minute or end.second or end.microsecond:
        raise ValueError("expected 1 to 48 complete hours")
    step = 60 if hourly else 10
    fields = ("fkl010h0", "dkl010h0") if hourly else ("fkl010z0", "dkl010z0")
    start = end - timedelta(hours=hours) + timedelta(minutes=step)
    destination = Path(end.strftime("%Y%m%dT%H.csv"))
    tmp = destination.with_suffix(".partial.csv")
    subprocess.run(
        [
            "/oprusers/osm/opr.inn/bin/jretrievedwh",
            "--stage",
            "prod",
            "--timeout",
            "300",
            "--seq-type",
            "surface",
            *selection,
            "--time",
            f"{start:%Y%m%d%H%M%S},{end:%Y%m%d%H%M%S},{step}",
            "--parameter-short-name",
            ",".join(fields),
            "--info",
            "lat,lon,elev,nat_abbr",
            "--quality-info",
            "15",
            "--data-quality-cat-nr-limit",
            "4",
            "--use-limitation",
            "50",
            "--format",
            "csv",
            "--delimiter",
            "CSV",
            "--show-records",
            "--output",
            str(tmp),
        ],
        env=dict(os.environ, OPR_HOME="/oprusers/osm"),
        check=True,
        stdout=subprocess.DEVNULL,
    )
    with tmp.open() as stream:
        rows = csv.reader(stream, delimiter=";")
        names = [k.strip().lower() for k in next(rows)]
        for key in fields:
            if names[names.index(key) + 3] != "dq":
                raise ValueError("missing quality")
        times = {r[names.index("termin")] for r in rows if len(r) >= len(names)}
        print("times", sorted(times)[:7], flush=True)
        expected = {
            (start + timedelta(minutes=step * j)).strftime("%Y%m%d%H%M%S")
            for j in range(60 // step * hours)
        }
        if not times or not times <= expected or (not hourly and times != expected):
            raise ValueError("incomplete observation time axis")
    os.replace(tmp, destination)
    destination.with_suffix(".csv.ready").touch()


if __name__ == "__main__":
    if sys.argv[1] in ("samples", "hourly"):
        retrieve(
            datetime.fromisoformat(sys.argv[2]),
            int(sys.argv[3]),
            os.environ.get("SAMPLE_SITES", ""),
            hourly=sys.argv[1] == "hourly",
        )
        raise SystemExit(0)
    grid = np.load(sys.argv[1])
    ends = [datetime(2020, 1, 14, 1), datetime(2020, 2, 11, 2), datetime(2020, 7, 15, 14)]
    for end in ends:
        save(Path(end.strftime("%Y%m%dT%H.npz")), **hicar(grid, end))
    for end in ends:
        retrieve(end)
