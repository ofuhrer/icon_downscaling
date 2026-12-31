"""Confirm that monthly packages reproduce the pilot and close the final interval."""

import json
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


def closing_inputs(day, hour):
    if (
        day["hours"] != 24
        or hour["hours"] != 1
        or day["first_hour"] + 23 != hour["first_hour"]
        or hour["first_hour"] != (STOP - START) // HOUR
        or day["kind"] != "historical_mlwind"
        or day["forcing"] != "direct"
        or day["lag_fill"] != [0] * 24
        or len(day["inputs"]) != 30
        or len(hour["inputs"]) != 7
    ):
        raise ValueError("expected the closing day and last hour")
    hashes = day["inputs"]
    expected = dict(
        day,
        hours=1,
        first_hour=day["first_hour"] + 23,
        lag_fill=[0],
        context_count=day["context_count"][-1:],
        inputs=[hashes[0], *hashes[24:26], hour["inputs"][3], *hashes[-3:]],
    )
    if hour != expected:
        raise ValueError("changed closing sources")


def final_day(root):
    """Check an independent one-hour pilot against the final slice of the daily archive."""
    from .audit import inspect
    from .cpu_check import variables
    from .edges import product, read
    from .holdout import SOURCE, MODEL
    from .joint_inventory import HISTORY, VERIFY
    from .retain_holdout import HICAR

    start = STOP - 24 * HOUR
    day = product(root / HISTORY, start)
    hour = root / VERIFY / (STOP - HOUR).strftime("%Y/%m/%Y%m%dT%H-01h.nc")
    read(day, start)
    m, identity = inspect(day)
    h, other = inspect(hour)
    if identity != other or identity[:2] != (SOURCE, HICAR):
        raise ValueError("changed grid or solver")
    closing_inputs(m, h)
    original = None
    for path, meta in ((day, m), (hour, h)):
        r = json.loads(path.with_suffix(".json").read_text())
        fixed = [r[k + "_sha256"] for k in ("station", "terrain", "exposure")]
        if (
            r["filename"] != path.name
            or r["sha256"] != digest(path)
            or r["hours"] != meta["hours"]
            or r["first_utc"] != (STOP - meta["hours"] * HOUR).isoformat()
            or r["stop_utc"] != STOP.isoformat()
            or r["model_sha256"] != MODEL
            or r["grid_sha256"] != identity[2]
            or r["target_sha256"] != meta["inputs"][-4]
            or (r["coordinator"], r["hicar"]) != identity[:2]
            or r["policy"] != "observed"
            or (original is not None and fixed != original)
        ):
            raise ValueError(f"wrong closing receipt {path}")
        original = fixed
        print(path.name, r["sha256"], path.stat().st_size)
    variables(day, hour, 1, offset=23)
    print("verified closing interval", h["first_hour"], h["context_count"])


if __name__ == "__main__":
    if sys.argv[1:2] == ["--final-day"]:
        (root,) = sys.argv[2:]
        final_day(Path(root))
    else:
        check(*map(Path, sys.argv[1:]))
