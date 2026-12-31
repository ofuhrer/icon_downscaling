"""Measure compressed 10 m payloads in memory, leaving the verified products untouched."""

from datetime import datetime
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import inspect
from .edges import product, read
from .produce import FIELDS


def compress(values):
    """Encode as a single variable with hourly chunks, and check the decoded data."""
    name = "payload.nc"
    f = nc.Dataset(name, mode="w", memory=1024, format="NETCDF4")
    try:
        dims = ("time", "y", "x")
        for k, size in zip(dims, values.shape, strict=True):
            f.createDimension(k, size)
        v = f.createVariable(
            "wind",
            values.dtype,
            dims,
            zlib=True,
            complevel=3,
            shuffle=True,
            chunksizes=(1, *values.shape[1:]),
            fill_value=False,
        )
        v[:] = values
    finally:
        buffer = f.close()
    with nc.Dataset(name, mode="r", memory=buffer) as check:
        out = check["wind"]
        out.set_auto_maskandscale(False)
        np.testing.assert_array_equal(out[:], values)
    return len(buffer)


def pack(x):
    if not np.isfinite(x).all() or np.max(abs(x)) >= 327.67:
        raise ValueError("cannot pack wind to centimetres per second")
    return np.rint(x.astype(float) * 100).astype("<i2")


def probe(folder, day, count):
    path = product(folder, day)
    read(path, day)
    meta, _ = inspect(path)
    if meta["hours"] != 24 or count not in (1, 24):
        raise ValueError("expected a single hour or a complete day")
    codes = {}
    with nc.Dataset(path) as f:
        for k in FIELDS:
            x = field(f[k], slice(0, count)).astype("<f4")
            q = pack(x)
            codes[k] = q
            err = q.astype(float) * 0.01 - x
            print(
                day.date(),
                count,
                k,
                compress(x),
                compress(q),
                float(abs(err).max()),
                float(err.mean()),
                flush=True,
            )
    # Quantizing components independently may violate the hourly triangle inequality.
    diff = (np.hypot(codes["u"].astype(float), codes["v"].astype(float)) - codes["speed"]) * 0.01
    print(
        day.date(),
        count,
        "excess",
        int((diff > 2e-5).sum()),
        diff.size,
        float(diff.max()),
        "daily file",
        path.stat().st_size,
        flush=True,
    )


if __name__ == "__main__":
    for date in sys.argv[3:]:
        probe(Path(sys.argv[1]), datetime.fromisoformat(date), int(sys.argv[2]))
