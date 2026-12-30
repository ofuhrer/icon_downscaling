"""Prepare a collocated speed target from a withheld MLWind window."""

import argparse
from datetime import datetime
from pathlib import Path
import os
import numpy as np

from .hybrid import EPOCH, remap
from hybrid_wind.analysis import Domain
from hybrid_wind.produce import period, HOUR


def build(source, window, start, n, output):
    dom = Domain(source / "domain.nc")
    dates = period(start, n)[1:]
    hours = np.array([(d - EPOCH) // HOUR for d in dates])
    with np.load(window) as ml:
        if not np.all(np.diff(ml["t"]) > 0):
            raise ValueError("non-monotonic MLWind times")
        idx = np.searchsorted(ml["t"], hours)
        np.testing.assert_array_equal(ml["t"][idx], hours)
        speed = ml["withheld"][idx][:, remap(ml["x"], ml["y"], dom.lon, dom.lat)]
    if not np.isfinite(speed).all() or np.min(speed) < 0:
        raise ValueError("invalid target speeds")
    pending = output.with_suffix(".partial.npz")
    with pending.open("xb") as f:
        np.savez(
            f,
            domain_sha256=dom.digest,
            ending_utc=np.array(dates, dtype="datetime64[s]"),
            speed_m_s=speed,
        )
    with np.load(pending) as a:
        np.testing.assert_array_equal(a["speed_m_s"], speed)
    if output.exists():
        raise FileExistsError(output)
    os.replace(pending, output)
    output.with_suffix(".npz.ready").touch()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("window", type=Path)
    p.add_argument("start", type=datetime.fromisoformat)
    p.add_argument("n", type=int)
    p.add_argument("output", type=Path)
    build(**vars(p.parse_args()))
