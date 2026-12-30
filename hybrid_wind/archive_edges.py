"""Confirm that monthly packages reproduce the pilot and close the final interval."""

from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np
from .analysis import field
from .audit import audit
from .daily import sealed
from .daily_product import published
from .produce import START, STOP, HOUR, digest


def verify(cycle, package, ends):
    src = sealed(cycle, "posterior")
    with np.load(src) as p, np.load(package) as a:
        if (
            str(p["policy"]) != "observed"
            or p["inputs"][0] != digest(sealed(cycle, "cycle"))
            or p["inputs"][1] != digest(package)
            or p["sources_sha256"] != digest(cycle / "sources")
            or set(a["ids"]) & set(a["excluded"])
        ):
            raise ValueError("incompatible station input or weather")
        ix = np.searchsorted(a["ending_utc"], ends)
        np.testing.assert_array_equal(a["ending_utc"][ix], ends)
        np.testing.assert_array_equal(p["context"], a["ids"])
        np.testing.assert_array_equal(p["ending_utc"], ends)
        np.testing.assert_array_equal(p["context_count"], np.isfinite(a["y"][ix]).sum(1))
        np.testing.assert_array_equal(p["lag_fill"], ends == np.datetime64(START + HOUR))
        print(cycle.name, "reporting", p["context_count"], "lag", p["lag_fill"])
        return str(a["mask_sha"]), list(p["inputs"][2:]), str(p["exposure_sha256"])


def check(old, early, late, start_month, end_month, block):
    times = np.array([START + HOUR, START + 2 * HOUR], dtype="datetime64[s]")
    left = verify(early, start_month, times)
    right = verify(late, end_month, np.array([STOP], dtype="datetime64[s]"))
    if left != right:
        raise ValueError("mixed versions")
    with np.load(sealed(early, "posterior")) as p, np.load(sealed(old, "posterior")) as ref:
        for k in ["x", "y", "context_count", "ending_utc", "lag_fill", "policy", "exposure_sha256"]:
            np.testing.assert_array_equal(p[k], ref[k])
        np.testing.assert_array_equal(p["inputs"][2:], ref["inputs"][2:])
        delta = abs(p["speed"] - ref["speed"])
        print("opening two maps max difference", delta.max())
        np.testing.assert_allclose(delta, 0, atol=1e-5, rtol=0)
    report = audit(block / "result", STOP - HOUR, STOP)
    if not report["complete"] or report["lag_filled"]:
        raise ValueError(report)
    path, m, _ = published(block)
    posterior = sealed(late, "posterior")
    with nc.Dataset(path) as f, np.load(posterior) as p, np.load(block / "target.npz") as t:
        if m["inputs"][3] != digest(block / "target.npz") or t["posterior_sha256"] != digest(
            posterior
        ):
            raise ValueError("target")
        np.testing.assert_array_equal(p["speed"], t["speed_m_s"])
        for k in ["x", "y", "context_count", "lag_fill"]:
            np.testing.assert_array_equal(field(f[k]), p[k])
        speed, u, v = [field(f[k]) for k in ("speed", "u", "v")]
        if speed.min() < 0 or np.any(np.hypot(u, v) > speed + 2e-5):
            raise ValueError("speed or components")
        print(
            m["first_hour"],
            speed.shape,
            "speed min mean max",
            speed.min(),
            speed.mean(),
            speed.max(),
            "maximum residual",
            field(f["max_flux_error"]).max(),
            "bytes",
            path.stat().st_size,
        )


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
