"""Compare blind, independently published trials, without the original scratch inputs."""

from datetime import datetime
import json
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .audit import inspect
from .daily import sealed
from .edges import product, read
from .joint_inventory import DRIVER, MANIFEST, VERIFY
from .joint_product import process
from .produce import digest
from .retain_holdout import check_binding, readback
from .stream_day import compare
from .year_samples import HICAR, SOURCE, key


def trial(root, day, revision, manifest, mode, schedule):
    path = root / "trial.json"
    if path.with_suffix(".json.ready").read_text().strip() != digest(path):
        raise ValueError("unsealed trial")
    record = json.loads(path.read_text())
    job = record["job"]
    common = dict(
        solver=SOURCE,
        hicar=HICAR,
        begin=day.isoformat(),
        inference=DRIVER,
        inference_manifest=MANIFEST,
    )
    attrs = dict(
        stream_driver=revision,
        stream_manifest=manifest,
        stream_mode=mode,
        stream_schedule=schedule,
        stream_library=record["stream_library"],
    )
    if root.name != "job-" + job or not (common | attrs).items() <= record.items():
        raise ValueError("trial provenance mismatch")
    wind = product(root / VERIFY, day)
    meta, _ = inspect(wind)
    receipt = json.loads(wind.with_suffix(".json").read_text())
    directory = root / "holdout_27e992e" / key(day)
    sample = sealed(directory, "sample")
    if (
        receipt["cycle"] != "cycle-" + job
        or receipt["block"] != "block-" + job
        or digest(wind) != record["wind"]
        or digest(sample) != record["sample"]
    ):
        raise ValueError("incorrect trial binding")
    with nc.Dataset(wind) as f:
        if any(getattr(f, k) != v for k, v in attrs.items()):
            raise ValueError("driver or compiled library changed")
    with np.load(sample) as data:
        check_binding(day, (directory / "sources").read_text().splitlines(), data, receipt, meta)
        readback(wind, data)
    limits = process(root, VERIFY, day, DRIVER, MANIFEST, DRIVER)
    if digest(limits) != record["limits"]:
        raise ValueError("changed limits")
    hashes = json.loads(limits.with_suffix(".json").read_text())["hashes"]
    print(job, "wind and limit bytes", wind.stat().st_size, limits.stat().st_size, digest(path))
    return wind, sample, (meta, read(wind, day), receipt["cycle_sha256"], hashes)


def same_samples(first, second):
    with np.load(first) as a, np.load(second) as b:
        if set(a.files) != set(b.files) or "product_sha" not in a:
            raise ValueError("different station schema")
        for k in a.files:
            # Each binding has already been validated against its own file.
            if k != "product_sha":
                np.testing.assert_array_equal(a[k], b[k], err_msg=k)


def run(revision, manifest, day, serial, cpu, gpu):
    def load(path, mode, schedule):
        return trial(Path(path), day, revision, manifest, mode, schedule)

    base, sample, expected = load(serial, "cpu", "serial")
    for path, mode in [(cpu, "cpu"), (gpu, "gpu")]:
        wind, candidate, actual = load(path, mode, "pipeline")
        if actual != expected or compare(wind, base, 24) != expected[0]:
            raise ValueError("different inputs, winds or packed limits")
        same_samples(sample, candidate)
        print(mode, "matched serial inputs, 14 wind variables, 24 limit pairs and holdout arrays")


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2], datetime.fromisoformat(sys.argv[3]), *sys.argv[4:])
