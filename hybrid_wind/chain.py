"""Verify historical block joins and their common raw and station inputs."""

from datetime import datetime
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import audit, inspect
from .produce import START, HOUR, digest, period


def check(posterior, folder, start, n):
    times = period(start, n)[1:]
    ends = np.array(times, dtype="datetime64[s]")
    report = audit(folder, start, times[-1])
    if not report["complete"] or report["counts"] != {"historical_mlwind": n}:
        raise ValueError(report)
    if (posterior.parent / "posterior.sha256").read_text().split()[0] != digest(posterior):
        raise ValueError("posterior checksum")
    with np.load(posterior) as p:
        np.testing.assert_array_equal(p["ending_utc"], ends)
        np.testing.assert_array_equal(p["x"], np.arange(2474125, 2844000, 250))
        np.testing.assert_array_equal(p["y"], np.arange(1059125, 1324000, 250))
        if str(p["policy"]) != "observed":
            raise ValueError("unknown GP covariance policy")
        gp = p["speed"]
        files = sorted(folder.glob("*/result/*.nc.ready"), key=lambda a: a.name)
        if len(files) < 2:
            raise ValueError("need adjacent blocks")
        previous = None
        boundary = None
        last = 0
        for marker in files:
            path = marker.with_suffix("")
            target = path.parent.parent / "target.npz"
            meta, _ = inspect(path)
            first = meta["first_hour"] - int((start - START) // HOUR) - 1
            size = meta["hours"]
            sl = slice(first, first + size)
            if (
                first != last
                or meta["inputs"][size + 2] != digest(target)
                or meta.get("forcing") != "direct"
            ):
                raise ValueError("gap or target mismatch")
            if boundary is not None and boundary != meta["inputs"][1]:
                raise ValueError("shared endpoint mismatch")
            boundary = meta["inputs"][size + 1]
            with np.load(target) as t, nc.Dataset(path) as f:
                if (
                    str(t["posterior_sha256"]) != digest(posterior)
                    or str(t["domain_sha256"]) != meta["inputs"][0]
                ):
                    raise ValueError("source mismatch")
                for k in ("x", "y"):
                    np.testing.assert_array_equal(field(f[k]), p[k])
                np.testing.assert_array_equal(t["context"], p["context"])
                for k in ("lag_fill", "context_count"):
                    np.testing.assert_array_equal(meta[k], p[k][sl])
                    np.testing.assert_array_equal(t[k], p[k][sl])
                np.testing.assert_array_equal(t["ending_utc"], ends[sl])
                np.testing.assert_array_equal(t["speed_m_s"], gp[sl])
                np.testing.assert_array_equal(field(f["station_support"]), t["support"])
                for i in range(size):
                    speed, u, v = [field(f[k], i) for k in ("speed", "u", "v")]
                    if speed.min() < 0 or (np.hypot(u, v) > speed + 2e-5).any():
                        raise ValueError("invalid wind")
                    change = 0 if previous is None else np.mean(abs(speed - previous))
                    if previous is not None and change == 0:
                        raise ValueError("frozen wind")
                    print(
                        ends[first + i],
                        meta["context_count"][i],
                        speed.mean(),
                        speed.min(),
                        speed.max(),
                        change,
                        float(f["max_flux_error"][i]),
                    )
                    previous = speed
            last += size
        if last != n:
            raise ValueError("unexpected block layout")
    print("verified", len(files), "blocks", report)


if __name__ == "__main__":
    check(
        Path(sys.argv[1]), Path(sys.argv[2]), datetime.fromisoformat(sys.argv[3]), int(sys.argv[4])
    )
