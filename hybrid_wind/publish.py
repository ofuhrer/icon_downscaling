"""Copy sealed historical analyses to private project storage with source receipts."""

from datetime import datetime
import fcntl
import json
import os
import re
from pathlib import Path
import sys
import tempfile
from time import monotonic

import numpy as np

from .audit import inspect
from .daily import sealed
from .daily_product import published
from .produce import START, HOUR, digest


def install(path, expected, writer):
    """Recover a renamed but unmarked file only when it has the expected digest."""
    if path.is_symlink():
        raise ValueError("unexpected link")
    if path.exists():
        if digest(path) != expected:
            raise ValueError(f"conflicting content at {path}")
        return False
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".transfer-", delete=False) as f:
        tmp = Path(f.name)
        writer(f)
        f.flush()
        os.fsync(f.fileno())
    if digest(tmp) != expected:
        raise ValueError("copy digest mismatch")
    os.replace(tmp, path)
    return True


def write_text(path, s):
    import hashlib

    content = s.encode("utf-8")
    return install(path, hashlib.sha256(content).hexdigest(), lambda f: f.write(content))


def transfer(src, dest, receipt):
    dest.mkdir(mode=0o700, parents=True, exist_ok=True)
    out = dest / src.name
    ready = out.with_suffix(".nc.ready")
    record = out.with_suffix(".json")
    sha = receipt["sha256"]

    def copy(f):
        with src.open("rb") as g:
            while piece := g.read(8 * 1024 * 1024):
                f.write(piece)

    with out.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if ready.exists() and (
            not out.is_file() or not record.is_file() or ready.read_text() != sha + "\n"
        ):
            raise ValueError("published product is inconsistent")
        new = install(out, sha, copy)
        write_text(record, json.dumps(receipt, sort_keys=True, indent=2) + "\n")
        write_text(ready, sha + "\n")
        fd = os.open(dest, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    return new


def preparation(block, start, meta, expected=None):
    file = block / "preparation.json"
    marker = block / "preparation.json.ready"
    if not (file.exists() or marker.exists() or expected):
        return {}
    if not file.is_file() or not marker.is_file() or digest(file) != marker.read_text().strip():
        raise ValueError("invalid preparation receipt")
    r = json.loads(file.read_text())
    verify_preparation(r, start, meta, expected)
    return dict(preparation=r, preparation_sha256=digest(file))


def verify_preparation(r, start, meta, expected=None):
    """Check the raw endpoint evidence against the sealed NetCDF signature."""
    n = meta["hours"]
    if (
        r["solver"] != meta["coordinator"]
        or r["hicar"] != meta["hicar"]
        or r["start"] != start.isoformat()
        or r["hours"] != n
        or not re.fullmatch("[a-f0-9]{40}", r["preprocessor"])
        or (expected and expected != r["preprocessor"])
    ):
        raise ValueError("incompatible preparation")
    endpoints = {(start + i * HOUR).isoformat(): meta["inputs"][1 + i] for i in range(n + 1)}
    for row in r["exceptions"]:
        if (
            endpoints.pop(row["valid"], None) != row["sha256"]
            or row["count"] < 1
            or not row["levels"]
            or not np.isfinite([row["peak"], row["clearance_m"]]).all()
            or row["peak"] <= 100
            or row["clearance_m"] <= 0
            or row["interfaces"] <= 0
        ):
            raise ValueError("unverified W exception")


def source(block, cycle):
    src, m, identity = published(block)
    start = START + (m["first_hour"] - 1) * HOUR
    n = m["hours"]
    if src.name != f"{start:%Y%m%dT%H}-{n:02d}h.nc" or not 1 <= n <= 24:
        raise ValueError("block date")
    values = (block / "sources").read_text().splitlines()
    origin = (cycle / "sources").read_text().splitlines()
    target = block / "target.npz"
    posterior = sealed(cycle, "posterior")
    if (
        values[:3] != [m["coordinator"], m["hicar"], "swiss"]
        or Path(values[-1]) != cycle
        or origin[:2] != values[:2]
        or digest(target) != m["inputs"][n + 2]
    ):
        raise ValueError("source mismatch")
    with np.load(target) as t, np.load(posterior) as p:
        inputs = list(map(str, p["inputs"]))
        if (
            inputs[0] != digest(sealed(cycle, "cycle"))
            or inputs[1:3] != origin[4:]
            or digest(cycle / "sources") != str(p["sources_sha256"])
            or digest(posterior) != str(t["posterior_sha256"])
            or str(t["domain_sha256"]) != m["inputs"][0]
            or str(p["policy"]) != "observed"
        ):
            raise ValueError("GP binding")
        end = np.datetime64(start, "s") + np.arange(1, n + 1) * np.timedelta64(1, "h")
        rows = np.searchsorted(p["ending_utc"], end)
        np.testing.assert_array_equal(p["ending_utc"][rows], end)
        np.testing.assert_array_equal(t["ending_utc"], end)
        np.testing.assert_array_equal(t["speed_m_s"], p["speed"][rows])
        for k in ["lag_fill", "context_count"]:
            np.testing.assert_array_equal(p[k][rows], m[k])
        np.testing.assert_array_equal(
            m["lag_fill"], (end == np.datetime64(START + HOUR)).astype(int)
        )
        record = dict(
            sha256=src.with_suffix(".nc.ready").read_text().strip(),
            filename=src.name,
            coordinator=m["coordinator"],
            hicar=m["hicar"],
            block=block.name,
            cycle=cycle.name,
            first_utc=start.isoformat(),
            stop_utc=(start + n * HOUR).isoformat(),
            hours=n,
            grid_sha256=identity[2],
            domain_sha256=m["inputs"][0],
            policy=str(p["policy"]),
            cycle_sha256=inputs[0],
            station_sha256=inputs[1],
            model_sha256=inputs[2],
            terrain_sha256=inputs[3],
            exposure_sha256=str(p["exposure_sha256"]),
            posterior_sha256=str(t["posterior_sha256"]),
            target_sha256=m["inputs"][n + 2],
        )
    record.update(preparation(block, start, m, os.getenv("PREPARATION_COMMIT")))
    return src, record


def main(block, cycle, dest):
    t0 = monotonic()
    src, receipt = source(block, cycle)
    folder = dest / datetime.fromisoformat(receipt["first_utc"]).strftime("%Y/%m")
    t1 = monotonic()
    copied = transfer(src, folder, receipt)
    t2 = monotonic()
    path = folder / src.name
    m, identity = inspect(path)
    if (
        identity[2] != receipt["grid_sha256"]
        or m["hours"] != receipt["hours"]
        or json.loads(path.with_suffix(".json").read_text()) != receipt
    ):
        raise ValueError("readback")
    print(
        "copied",
        copied,
        path.name,
        path.stat().st_size,
        "source, transfer, readback seconds",
        t1 - t0,
        t2 - t1,
        monotonic() - t2,
        flush=True,
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
