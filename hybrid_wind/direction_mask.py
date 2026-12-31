"""Experimental one-bit direction warning on a closed national wind day."""

from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import inspect
from .corridor_stream_audit import receipt
from .daily import sealed
from .daily_product import indices
from .produce import digest
from .replay import save
from .season_read import publish_extract, source


def warning(u, v, east, north):
    """Flag weak model vectors, undefined parent direction or disagreement >45 degrees."""
    if (
        u.shape != v.shape
        or east.shape != north.shape
        or u.shape != tuple(4 * k for k in east.shape)
    ):
        raise ValueError("incompatible wind grids")
    if u.ndim != 2 or any(not np.isfinite(k).all() for k in (u, v, east, north)):
        raise ValueError("missing hourly wind")
    h, w = east.shape
    x, y = [k.astype(float, copy=False).reshape(h, 4, w, 4) for k in (u, v)]
    a, b = [k.astype(float, copy=False)[:, None, :, None] for k in (east, north)]
    # For a nonzero pair, angle exceeds 45 degrees iff |cross| exceeds dot.
    flag = (np.hypot(x, y) < 1) | (np.hypot(a, b) <= 1e-6) | (abs(x * b - y * a) > x * a + y * b)
    return flag.reshape(u.shape)


def run(root, archive, day, job, reader, expected):
    record, wind, _ = receipt(archive / f"job-{job}", day, *source(day, job))
    meta, _ = inspect(wind)
    weather = sealed(root / f"data/cycle-{job}", "cycle")
    sites = sealed(root / f"hybrid/season-{reader}", day)
    if digest(weather) != record["recipe"][0] or digest(sites) != expected:
        raise ValueError("changed weather or site extract")
    with nc.Dataset(wind) as w, np.load(weather) as data, np.load(sites) as s:
        if s["product_sha"] != record["wind"] or meta["hours"] != 24:
            raise ValueError("mismatched wind")
        ends = np.datetime64(day, "h") + np.arange(1, 25)
        for a in (data, s):
            np.testing.assert_array_equal(a["ending_utc"], ends)
        np.testing.assert_array_equal(
            field(w["time"]), (ends - np.datetime64("2005-01-01T00")).astype(int)
        )
        j, i = indices(dict(context=data["ids"], x=field(w["x"]), y=field(w["y"])), s)
        east, north = [
            data["NWP_" + k + "_10M_AV"][:, len(data["ids"]) :].reshape(24, 265, 370) for k in "UV"
        ]
        flags = []
        support = field(w["station_support"]) == 1
        for t in range(24):
            u, v = [field(w[k], t) for k in ("u", "v")]
            flags.append(warning(u, v, east[t], north[t]))
        flags = np.stack(flags)
        x, y = s["wind"][:, 1:].astype(float).transpose(1, 0, 2)
        a, b = s["u"].astype(float), s["v"].astype(float)
        turn = np.degrees(np.arctan2(abs(x * b - y * a), x * a + y * b))
        independent = (np.hypot(x, y) < 1) | (np.hypot(a, b) <= 1e-6) | (turn > 45)
        np.testing.assert_array_equal(flags[:, j, i], independent)
        packed = np.packbits(flags, axis=-1, bitorder="little")
        np.testing.assert_array_equal(np.unpackbits(packed, axis=-1, bitorder="little"), flags)
        dest = Path("direction.npz")
        save(
            dest,
            ending_utc=ends,
            x=field(w["x"]),
            y=field(w["y"]),
            wind=record["wind"],
            weather=record["recipe"][0],
            little_endian_bits=packed,
            site_sha=expected,
        )
        _, sha = publish_extract(Path.cwd(), "direction")
        print("direction", sha, dest.stat().st_size, "bytes")
        print(
            "warned, total, full support fraction, matching station hours",
            flags.sum(),
            flags.size,
            flags[:, support].mean(),
            independent.size,
        )


if __name__ == "__main__":
    root, archive, day, job, reader, sha = sys.argv[1:]
    run(Path(root), Path(archive), day, int(job), int(reader), sha)
