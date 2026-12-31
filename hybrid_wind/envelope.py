"""Asymmetric 10 m speed bounds on a closed national wind analysis."""

import fcntl
import hashlib
import os
from pathlib import Path
import tempfile

import netCDF4 as nc
import numpy as np

from .analysis import field
from .produce import digest
from .publish import write_text
from .spread import STEP, FILL, axes

EXPANDED = "97eb909183d9f31c5d5060bf3ad6e88d696d0845503d080865cef31db4fea3aa"
ANNUAL = "95aa24bf8ea3ae9a7467542bab609df555064f6b7fe99363097aa4676ddb3e86"


def translate(lo, hi, mean, speed):
    if (
        any(x.shape != speed.shape or not np.isfinite(x).all() for x in (lo, hi, mean, speed))
        or np.any(lo > mean)
        or np.any(mean > hi)
        or np.any(speed < 0)
    ):
        raise ValueError("invalid translated interval")
    return (lo - mean + speed).clip(min=0), hi - mean + speed


def envelope(lo, hi, mean, speed):
    """Include both statistical and translated bounds, with no fitted factor."""
    left, right = translate(lo, hi, mean, speed)
    return np.minimum(lo, left), np.maximum(hi, right)


METHOD = "Experimental 90% station speed envelope from expanded GP calibration and projected wind"
NAMES = ("speed_lower", "speed_upper")


def pack_bounds(lo, hi, wind, support):
    """Round outwards to preserve interval inclusion, mask the tapered rim."""
    if (
        wind.ndim != 2
        or any(v.shape != wind.shape or not np.isfinite(v).all() for v in (wind, lo, hi, support))
        or np.any((support < 0) | (support > 1))
        or not np.any(support == 1)
        or np.any((lo < 0) | (lo > wind) | (wind > hi) | (hi <= lo))
    ):
        raise ValueError("invalid wind bounds or support")
    codes = np.stack([np.floor(lo.astype(float) / STEP), np.ceil(hi.astype(float) / STEP)])
    if np.any(codes >= FILL):
        raise ValueError("outside packing range")
    codes[:, support != 1] = FILL
    return codes.astype("u2")


def frame(source, hour, result, index):
    mid = field(source["speed"], int(hour))
    lo, hi = envelope(
        *(result[k][index].astype(float) for k in ("lower", "upper", "conditional")), mid
    )
    return lo, hi, mid


def write(path, source, hours, signature, result):
    support = field(source["station_support"])
    with nc.Dataset(path, "w") as f:
        f.signature = signature
        f.method = METHOD
        axes(f, source, hours)
        z = f.createVariable("height", "f4")
        z.units, z.positive, z.standard_name = "m", "up", "height"
        z.assignValue(10)
        for name in NAMES:
            v = f.createVariable(
                name,
                "u2",
                ("time", "y", "x"),
                fill_value=FILL,
                zlib=True,
                complevel=2,
                chunksizes=(1, min(256, len(f["y"])), min(256, len(f["x"]))),
            )
            v.long_name = (
                f"Experimental {name.split('_')[1]} bound for hourly mean station wind speed"
            )
            v.units = "m s-1"
            v.coordinates = "height"
            v.comment = "Use with linked 10 m speed. Full station support only. Coverage varies by terrain and weather. Excludes direction."
        for index, hour in enumerate(hours):
            codes = pack_bounds(*frame(source, hour, result, index), support)
            for name, values in zip(NAMES, codes, strict=True):
                f[name][index] = values
        for name in NAMES:
            f[name].scale_factor = STEP


def verify(path, source, hours, signature, result):
    support = field(source["station_support"])
    valid = support == 1
    hashes = []
    peak = np.zeros(2)
    with nc.Dataset(path) as f:
        if (
            f.signature != signature
            or f.method != METHOD
            or f.epsg != source.epsg
            or f["height"].getValue() != 10
            or f["height"].units != "m"
            or f["time"].units != source["time"].units
            or f["time"].calendar != source["time"].calendar
            or f["time"].bounds != "time_bounds"
        ):
            raise ValueError("wrong envelope metadata")
        for k in ("x", "y"):
            np.testing.assert_array_equal(field(f[k]), field(source[k]))
            if f[k].units != "m":
                raise ValueError("wrong coordinate units")
        for k in ("time", "time_bounds", "lag_fill", "context_count"):
            np.testing.assert_array_equal(field(f[k]), field(source[k], hours))
        for name in NAMES:
            v = f[name]
            if (
                v.scale_factor != STEP
                or v._FillValue != FILL
                or v.units != "m s-1"
                or v.dtype != np.dtype("u2")
                or v.dimensions != ("time", "y", "x")
            ):
                raise ValueError("wrong packing metadata")
        for index, hour in enumerate(hours):
            lo, hi, wind = frame(source, hour, result, index)
            expected = pack_bounds(lo, hi, wind, support)
            for j, name in enumerate(NAMES):
                values = f[name][index]
                np.testing.assert_array_equal(np.ma.getmaskarray(values), ~valid)
                x = values.data[valid]
                delta = (x - (lo, hi)[j][valid]) * (-1 if j == 0 else 1)
                if (
                    not np.isfinite(delta).all()
                    or delta.min() < -1e-10
                    or delta.max() > STEP + 1e-10
                ):
                    raise ValueError("inward or excessive rounding")
                np.testing.assert_array_equal(x, expected[j][valid] * STEP)
                peak[j] = max(peak[j], delta.max())
            hashes.append(hashlib.sha256(expected.astype("<u2", copy=False).tobytes()).hexdigest())
    return np.array(hashes), peak


def store(path, source, hours, signature, result):
    """Publish a fully checked file or verify identical output on retry."""
    marker = path.with_suffix(".nc.ready")
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if (
            path.is_symlink()
            or marker.is_symlink()
            or (
                marker.exists()
                and (not path.is_file() or marker.read_text().strip() != digest(path))
            )
        ):
            raise ValueError("damaged envelope publication")
        new = not path.exists()
        current = path
        if new:
            with tempfile.NamedTemporaryFile(
                dir=path.parent, prefix=".envelope-", delete=False
            ) as tmp:
                current = Path(tmp.name)
            write(current, source, hours, signature, result)
        hashes, peak = verify(current, source, hours, signature, result)
        sha = digest(current)
        if new:
            os.replace(current, path)
        write_text(marker, sha + "\n")
        return new, hashes, peak, sha
