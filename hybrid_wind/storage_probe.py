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
from .envelope import STEP, NAMES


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


def pack_vector(speed, u, v):
    """Keep speed on the envelope lattice and enforce the vector inequality in integer units."""
    values = (speed, u, v)
    for a in values:
        if a.shape != speed.shape or not np.isfinite(a).all() or np.max(abs(a)) >= 32767 * STEP:
            raise ValueError("invalid field or packing overflow")
    s, x, y = (a.astype("f8") / STEP for a in values)
    r = np.hypot(x, y)
    if (s < 0).any() or (r > s + 2e-5 / STEP).any():
        raise ValueError("invalid hourly wind")
    qs, qx, qy = (np.rint(a).astype("<i2") for a in (s, x, y))
    outside = np.hypot(qx.astype(float), qy.astype(float)) > qs
    factor = np.minimum(1.0, qs[outside] / r[outside])
    for q, a in ((qx, x), (qy, y)):
        q[outside] = np.trunc(factor * a[outside]).astype("<i2")
    if (qx.astype("i8") ** 2 + qy.astype("i8") ** 2 > qs.astype("i8") ** 2).any():
        raise ValueError("inconsistent packed velocity")
    return qs, qx, qy


def probe(folder, day, count):
    from .joint_inventory import DRIVER, MANIFEST, VERIFY
    from .joint_product import process

    path = product(folder, day)
    read(path, day)
    meta, _ = inspect(path)
    if folder.name != VERIFY or meta["hours"] != 24 or count not in (1, 24):
        raise ValueError("expected a single hour or a complete verification day")
    envelope = process(folder.parent, VERIFY, day, DRIVER, MANIFEST, DRIVER)
    with nc.Dataset(path) as f, nc.Dataset(envelope) as b:
        raw = [field(f[k], slice(0, count)).astype("<f4") for k in FIELDS]
        codes = [np.empty(a.shape, dtype="<i2") for a in raw]
        n_excess = 0
        peak = angle = 0.0
        support = field(f["station_support"]) == 1
        for i in range(count):
            s, u, v = (a[i] for a in raw)
            excess = (np.hypot(pack(u).astype(float), pack(v).astype(float)) - pack(s)) * 0.01
            n_excess += int((excess > 2e-5).sum())
            peak = max(peak, float(excess.max()))
            q = pack_vector(s, u, v)
            for a, x in zip(codes, q, strict=True):
                a[i] = x
            lo, hi = (b[k][i].filled(np.nan)[support] for k in NAMES)
            mid = q[0][support] * STEP
            if not ((lo <= mid) & (mid <= hi)).all():
                raise ValueError("outside packed interval")
            use = np.hypot(u, v) >= 1.0
            a, c = q[1][use].astype(float), q[2][use].astype(float)
            theta = np.arctan2(abs(a * v[use] - c * u[use]), a * u[use] + c * v[use])
            angle = max(angle, float(np.degrees(theta).max(initial=0)))
    for k, x, q in zip(FIELDS, raw, codes, strict=True):
        err = q.astype(float) * STEP - x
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
    print(
        day.date(),
        count,
        "naive excess",
        n_excess,
        raw[0].size,
        peak,
        "max degrees",
        angle,
        "threshold changes",
        int(((raw[0] > 8) != (codes[0] * STEP > 8)).sum()),
        "daily file",
        path.stat().st_size,
        flush=True,
    )


if __name__ == "__main__":
    for date in sys.argv[3:]:
        probe(Path(sys.argv[1]), datetime.fromisoformat(date), int(sys.argv[2]))
