"""Bind a private 2019 station sample to the durable national product before retention."""

from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import inspect
from .daily import sealed
from .holdout import MODEL, SOURCE
from .operational import locate
from .produce import START, HOUR, digest
from .publish import install, write_text
from .reconcile import scoped_receipt

HICAR = "0294a983bcd7077d8f5ca605cce19d2755deed83"
READERS = {
    "4130d748849a58ad5c299edafdc4d9cf614f3a94",
    "72b798948abe89e89ed63f5dad61d10593d14eeb",
    "4e72e2b26567701a54febc82cfcd4c2c709abbef",
}


def check_binding(start, sources, sample, receipt, meta):
    when = start.isoformat(timespec="hours")
    if (
        start.year != 2019
        or start != start.replace(hour=0, minute=0, second=0, microsecond=0)
        or len(sources) != 7
        or sources[0] not in READERS
        or sources[1:4] != [HICAR, when, "24"]
        or sources[6].split(",") != list(sample["ids"])
        or len(set(sample["ids"])) != 48
        or not set(sample["ids"]) <= set(sample["excluded"])
        or receipt["cycle"] != "cycle-" + sources[4]
        or receipt["block"] != "block-" + sources[5]
        or receipt["first_utc"] != start.isoformat()
        or receipt["stop_utc"] != (start + 24 * HOUR).isoformat()
        or receipt["policy"] != "observed"
        or receipt["hours"] != 24
        or receipt["coordinator"] != SOURCE
        or receipt["hicar"] != HICAR
        or receipt["model_sha256"] != MODEL
        or meta["coordinator"] != SOURCE
        or meta["hicar"] != HICAR
        or meta["kind"] != "historical_mlwind"
        or meta.get("forcing") != "direct"
        or meta["hours"] != 24
        or meta["first_hour"] != 1 + (start - START) // HOUR
        or meta["lag_fill"] != [0] * 24
        or meta["inputs"][0] != receipt["domain_sha256"]
        or meta["inputs"][26] != receipt["target_sha256"]
        or sample["source"] != SOURCE
        or sample["model_sha"] != MODEL
        or sample["station_sha"] != receipt["station_sha256"]
        or sample["posterior_sha"] != receipt["posterior_sha256"]
        or sample["product_sha"] != receipt["sha256"]
    ):
        raise ValueError("incompatible day, sample, or publication")
    np.testing.assert_array_equal(sample["context_count"], meta["context_count"])
    np.testing.assert_array_equal(sample["loo_count"], meta["context_count"])
    np.testing.assert_array_equal(
        sample["ending_utc"], np.datetime64(start, "h") + np.arange(1, 25)
    )
    prep = scoped_receipt(receipt, start, meta)
    if start == datetime(2019, 7, 1) and prep != (
        "ee7a0d523fc6352488112b1c95e29d7c8d92df8a0eabc6b6fbcc60cba2d9f531"
    ):
        raise ValueError("missing reviewed vertical wind evidence")


def readback(path, sample):
    with nc.Dataset(path) as f:
        if f.epsg != 2056:
            raise ValueError("not LV95")
        i, dx = locate(field(f["x"]), sample["e"])
        j, dy = locate(field(f["y"]), sample["n"])
        if not ((dx > 0) & (dy > 0) & (field(f["station_support"])[j, i] == 1)).all():
            raise ValueError("outside analysis support")
        for var, key in (("speed", "hybrid"), ("u", "hybrid_u"), ("v", "hybrid_v")):
            expected = sample[key]
            if expected.shape != (24, 48):
                raise ValueError("incomplete station sample")
            for h in range(24):
                np.testing.assert_array_equal(field(f[var], h)[j, i], expected[h])
        return j, i


def keep(folder, path, src):
    """Publish the small private verification extract only after an exact readback."""
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    sha = digest(path)
    with (folder / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        out = folder / "sample.npz"
        marker = out.with_suffix(".npz.ready")
        if marker.exists() and (
            digest(sealed(folder, "sample")) != sha or (folder / "sources").read_text() != src
        ):
            raise ValueError("conflicting verification sample")
        copied = install(out, sha, lambda f: f.write(path.read_bytes()))
        write_text(folder / "sources", src)
        write_text(folder / "sample.sha256", sha + "  sample.npz\n")
        write_text(marker, "")
        sealed(folder, "sample")
        return copied


def run(root, job):
    path = sealed(job, "sample")
    src = (job / "sources").read_text()
    lines = src.splitlines()
    start = datetime.fromisoformat(lines[2])
    key = start.strftime("%Y/%m/%Y%m%dT%H")
    ncpath = root / "pilot_27e992e" / (key + "-24h.nc")
    meta, identity = inspect(ncpath)
    record = json.loads(ncpath.with_suffix(".json").read_text())
    if (
        record["grid_sha256"] != identity[2]
        or record["filename"] != ncpath.name
        or record["sha256"] != ncpath.with_suffix(".nc.ready").read_text().strip()
    ):
        raise ValueError("wrong product receipt")
    with np.load(path) as sample:
        check_binding(start, lines, sample, record, meta)
        readback(ncpath, sample)
    dest = root / "holdout_27e992e" / key
    new = keep(dest, path, src)
    if keep(dest, path, src):
        raise ValueError("unexpected second write")
    print(
        "verified",
        ncpath.name,
        "3456 values, copied",
        new,
        "bytes",
        path.stat().st_size,
        "checksum",
        digest(path),
        flush=True,
    )


if __name__ == "__main__":
    print("verification job", os.environ.get("SLURM_JOB_ID"))
    for folder in sys.argv[2:]:
        run(Path(sys.argv[1]), Path(folder))
