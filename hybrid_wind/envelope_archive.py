"""Retain a verified full-day envelope and audit it without scratch dependencies."""

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import inspect
from .daily import sealed
from .edges import binding, product
from .envelope import FILL, METHOD, NAMES, STEP
from .joint import calibration
from .produce import digest
from .publish import transfer
from .retain_holdout import HICAR

REV = "ce20bb2c1d85b44e48a0329395426cfea073d05c"
JOINT = "8979f5820c37fb16ea3c02a2840054d84a08b81a"


def overlap(a, b):
    t = np.searchsorted(a["ending_utc"], b["ending_utc"])
    x, y = (json.loads(str(f["signature"])) for f in (a, b))
    joint = x["revision"] == JOINT and x.get("mode") == "joint"
    expected = {2: 1, 24: 24} if joint else {24: 1}
    if (
        expected.get(len(a["ending_utc"])) != len(t)
        or y["revision"] != REV
        or y.get("mode", "separate") != "separate"
        or np.any(t >= len(a["ending_utc"]))
        or len(set(t)) != len(t)
    ):
        raise ValueError("wrong control window or revision")
    for k in (
        "hashes",
        "ending_utc",
        "hybrid",
        "conditional",
        "speed",
        "lower",
        "upper",
        "counts",
        "lag",
    ):
        np.testing.assert_array_equal(a[k][t], b[k])
    np.testing.assert_array_equal(a["bounds"][:, t], b["bounds"])
    np.testing.assert_array_equal(a["ids"], b["ids"])
    for k in ("product", "receipt", "posterior", "table", "fit", "hicar", "grid"):
        if x[k] != y[k]:
            raise ValueError("pilot source changed")


def signature(wind, start, *, revision=JOINT):
    info, identity = inspect(wind)
    bind = binding(wind, start)
    r = json.loads(wind.with_suffix(".json").read_text())
    table, fit = calibration(start)
    if (
        r["grid_sha256"] != identity[2]
        or info["kind"] != "historical_mlwind"
        or info["hours"] != 24
        or info["inputs"][26] != r["target_sha256"]
        or (r["coordinator"], r["hicar"]) != identity[:2]
    ):
        raise ValueError("wrong linked wind")
    return dict(
        product=r["sha256"],
        receipt=bind["receipt"],
        grid=identity[2],
        posterior=r["posterior_sha256"],
        table=table,
        fit=fit,
        first=0,
        count=24,
        revision=revision,
        hicar=HICAR,
        mode="joint",
    )


def audit(path, wind, sig, *, capture=None):
    """Independently hash the raw integer pairs and check containment with both grids open."""
    sha = digest(path)
    if path.with_suffix(".nc.ready").read_text().strip() != sha:
        raise ValueError("unverified interval file")
    hashes = []
    with nc.Dataset(path) as a, nc.Dataset(wind) as w:
        if (
            json.loads(a.signature) != sig
            or a.epsg != 2056
            or w.epsg != a.epsg
            or a.method != METHOD
            or a["time"].units != w["time"].units
            or a["time"].calendar != w["time"].calendar
            or a["time"].bounds != "time_bounds"
            or a["height"].getValue() != 10
            or a["height"].units != "m"
            or len(a["time"]) != 24
        ):
            raise ValueError("wrong envelope metadata")
        for k in ("time", "time_bounds", "context_count", "lag_fill", "x", "y"):
            np.testing.assert_array_equal(field(a[k]), field(w[k]))
        for name in NAMES:
            v = a[name]
            if (
                v.dimensions != ("time", "y", "x")
                or v.dtype != np.dtype("u2")
                or v.units != "m s-1"
                or v._FillValue != FILL
                or v.scale_factor != STEP
                or "add_offset" in v.ncattrs()
            ):
                raise ValueError("wrong packed format")
            v.set_auto_maskandscale(False)
        mask = field(w["station_support"]) == 1
        for i in range(24):
            codes = np.stack([a[k][i] for k in NAMES])
            if not np.all((codes != FILL) == mask[None]):
                raise ValueError("wrong support mask")
            lo, hi = codes[:, mask] * STEP
            speed = field(w["speed"], i)[mask]
            if not ((lo <= speed) & (speed <= hi) & (lo < hi)).all():
                raise ValueError("projected speed outside bounds")
            hashes.append(hashlib.sha256(codes.astype("<u2", copy=False).tobytes()).hexdigest())
            if capture is not None:
                capture(i, codes, a.signature, sha)
    return dict(sha256=sha, hashes=hashes, signature=sig, filename=path.name)


def retain(root, archive, start, joint=None, control=None, *, capture=None):
    wind = product(root / archive, start)
    sig = signature(wind, start)
    dest = root / "envelope_8979f58" / archive / start.strftime("%Y/%m/%Y%m%dT00")
    path = dest / "envelope.nc"
    if joint is not None:
        if control is None:
            raise ValueError("need the independent full day")
        src = joint / path.name
        record = audit(src, wind, sig)
        with np.load(sealed(joint, "sample")) as a, np.load(sealed(control, "sample")) as b:
            overlap(a, b)
            if record["sha256"] != a["checksum"] or json.loads(str(a["signature"])) != sig:
                raise ValueError("changed sample")
            np.testing.assert_array_equal(record["hashes"], a["hashes"])
        print("copied", transfer(src, dest, record))
        if transfer(src, dest, record):
            raise ValueError("unexpected second transfer")
    result = audit(path, wind, sig, capture=capture)
    if result != json.loads(path.with_suffix(".json").read_text()):
        raise ValueError("wrong archive receipt")
    print(start.date(), len(result["hashes"]), path.stat().st_size, result["sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("archive", choices=("calendar_pilot_27e992e", "pilot_27e992e"))
    parser.add_argument("day", type=lambda s: datetime.strptime(s, "%Y-%m-%d"))
    parser.add_argument("--retain", nargs=2, type=Path, metavar=("JOINT", "CONTROL"))
    args = parser.parse_args()
    retain(args.root, args.archive, args.day, *(args.retain or ()))
