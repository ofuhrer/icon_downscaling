"""Map delivered MLWind to a closed hicarprep domain for an engineering test.

The delivered fields can condition on verification stations. Never use this
adapter for a holdout comparison. Fade the innovation across the last 5 km
inside the ML grid. The outer buffer receives no direct speed increments.
"""

import argparse
from pathlib import Path
from datetime import datetime
import os

import netCDF4 as nc
import numpy as np
from pyproj import Transformer

from .produce import digest, period


def locate(axis, points):
    if (
        len(axis) < 2
        or not np.all(np.abs(np.diff(axis)) == 250)
        or not np.all(np.diff(axis) == axis[1] - axis[0])
    ):
        raise ValueError("expected monotone 250 m coordinates")
    edge = 125 + np.minimum(points - axis.min(), axis.max() - points)
    loc = np.floor((points - axis[0]) / (axis[1] - axis[0]) + 0.5).astype(int)
    return np.clip(loc, 0, len(axis) - 1), edge


def build(source, archive, start, n, output):
    dates = period(start, n)[1:]
    with nc.Dataset(source) as dom:
        e, north = Transformer.from_crs(4326, 2056, always_xy=True).transform(
            dom["lon"][:], dom["lat"][:]
        )
        aligned = getattr(dom, "epsg", None) == 2056
        if aligned:
            east, northing = np.meshgrid(dom["x"][:], dom["y"][:])
            np.testing.assert_allclose(e, east, atol=0.1, rtol=0)
            np.testing.assert_allclose(north, northing, atol=0.1, rtol=0)
            rim = np.asarray(dom["support"][:])
    fields = []
    support = None
    for d in dates:
        (p,) = archive.glob(f"WmeanH_ch01r.swiss.lv95_{d:%Y%m}*.nc")
        with nc.Dataset(p) as f:
            t = f["time"]
            (idx,) = np.flatnonzero(
                t[:] == nc.date2num(d, t.units, calendar=getattr(t, "calendar", "standard"))
            )
            i, dx = locate(np.asarray(f["E"][:], float), e)
            j, dy = locate(np.asarray(f["N"][:], float), north)
            if aligned:
                np.testing.assert_array_equal(np.asarray(f["E"][:])[i], east)
                np.testing.assert_array_equal(np.asarray(f["N"][:])[j], northing)
                taper = rim
            else:
                taper = np.clip(np.minimum(dx, dy) / 5000, 0, 1)
            if not np.isfinite(taper).all() or taper.max() != 1:
                raise ValueError("MLWind coverage")
            if support is not None:
                np.testing.assert_array_equal(support, taper)
            support = taper
            v = f["WmeanH"]
            print(p.name, d, str(getattr(v, "units", "")), flush=True)
            if getattr(v, "units", None) != "m s-1":
                raise ValueError("unexpected MLWind units")
            if v.dimensions[1:] != (f["N"].dimensions[0], f["E"].dimensions[0]):
                raise ValueError("unexpected MLWind order")
            field = v[idx].filled(np.nan)[j, i]
            if not np.isfinite(field).all() or field.min() < 0:
                raise ValueError("missing or invalid MLWind speeds")
            fields.append(field)
    print("full and partial or no support", np.sum(support == 1), np.sum(support < 1), flush=True)
    pending = output.with_suffix(".partial.npz")
    if output.exists():
        raise FileExistsError(output)
    with pending.open("xb") as f:
        np.savez(
            f,
            domain_sha256=digest(source),
            ending_utc=np.array(dates, dtype="datetime64[s]"),
            speed_m_s=fields,
            support=support.astype("f4"),
            conditioning="operational_mlwind",
        )
    with np.load(pending) as a:
        np.testing.assert_array_equal(a["speed_m_s"], fields)
    os.replace(pending, output)
    output.with_suffix(".npz.ready").touch()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("archive", type=Path)
    p.add_argument("start", type=datetime.fromisoformat)
    p.add_argument("n", type=int)
    p.add_argument("output", type=Path)
    build(**vars(p.parse_args()))
