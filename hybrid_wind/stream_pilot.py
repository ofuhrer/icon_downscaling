"""Seal a single blind trial separately from the frozen verification year."""

from datetime import datetime
import json
import os
from pathlib import Path
import sys

import netCDF4 as nc

from .edges import product
from .joint_inventory import DRIVER, MANIFEST, VERIFY
from .produce import digest
from .publish import write_text
from .stream_day import pilot_layout
from .year_samples import HICAR, SOURCE, key, manifest


def seal(root, work, mode, schedule):
    pilot_layout(None, mode, schedule, 24)
    day = datetime.fromisoformat(os.environ["BEGIN"])
    job = os.environ["SLURM_JOB_ID"]
    if root.name != "job-" + job or work.name != "block-" + job:
        raise ValueError("wrong attempt")
    wind = product(root / VERIFY, day)
    limits = root / "envelope_window_v1" / VERIFY / key(day) / "envelope.nc"
    sample = root / "holdout_27e992e" / key(day) / "sample.npz"
    selection = Path("selection.json")
    pair = [digest(sample), digest(wind)]
    if manifest(selection) != {key(day): pair}:
        raise ValueError("wrong day or verification extract")
    attrs = dict(
        stream_driver=os.environ["STREAM_REV"],
        stream_manifest=os.environ["STREAM_SHA"],
        stream_mode=mode,
        stream_schedule=schedule,
        stream_library=digest(work / "remap.so"),
    )
    with nc.Dataset(wind) as f:
        if any(getattr(f, k) != v for k, v in attrs.items()):
            raise ValueError("wrong stream provenance")
    bounds = digest(limits)
    if bounds != limits.with_suffix(".nc.ready").read_text().strip():
        raise ValueError("changed limits")
    record = dict(
        **attrs,
        job=job,
        begin=day.isoformat(),
        solver=SOURCE,
        hicar=HICAR,
        inference=DRIVER,
        inference_manifest=MANIFEST,
        selection=digest(selection),
        sample=pair[0],
        wind=pair[1],
        limits=bounds,
    )
    receipt = root / "trial.json"
    write_text(receipt, json.dumps(record, sort_keys=True, indent=2) + "\n")
    write_text(receipt.with_suffix(".json.ready"), digest(receipt) + "\n")
    print("sealed blind trial", job, digest(receipt))


if __name__ == "__main__":
    seal(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:])
