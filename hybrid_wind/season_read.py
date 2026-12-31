"""Audit one seasonal forecast and reconstruct the speed and vector before projection."""

import json
import os
from pathlib import Path
import sys

import numpy as np

from .audit import inspect
from .corridor_stages import CASES, reconstruct
from .corridor_stream_audit import receipt
from .corridor_stream_sites import extract, PAIR
from .daily import sealed
from .produce import digest
from .publish import write_text
from .season_sample import WAVES, MONTHLY, REPLICATION, MINIMUM, OPENING, JANUARY_FILL

PRODUCER = (
    "28f837200e4a802bca498477b3ae28991f1a091f",
    "3c3ffbfe3d73aebe17e7b8c6d9f6ebf4d0dbdf59ff6b305fe0636366d7274e4e",
)
ADDITIONAL = (
    "019a298a14edbf6208748ea3cf7fa84316d2c587",
    "0b188a7b5ca32f5b94af8246e103b1c9c28e6cd6b10bf3d068499d59547dbe17",
)

REPLICA = (
    "1bbd54a8d3f792445b82653010308b7ecd3b528d",
    "9ef9d3e8b74826ee5af5eb64573df4b2a0f2744c8d55d8dae2c6ed11d3136aa6",
)


SPARSE = (
    "727a1cad82a3361ab96a2c7dd7304c3eb8160b55",
    "b1fa33dcbb9f8563b385cea25d04fd5a24c7b23ff962269edbf7cfbb2bcdd3cf",
)


FIRST_WEEK = (
    "f4b2eb5205d006f41ec02a6ec5469c2c87e77e0f",
    "2642d61cefd01a76741a9e937a7ccb3cb9ff6f7f17ea1abfa92113a7413d219f",
)


WINTER = (
    "f5df63c953a615387dd959a49442f93f8ac8d79d",
    "b17d1a15b6ca3eb5247993a12366367d23ed3c309e38485735149b503e2c7803",
)


def producer(day):
    if day in JANUARY_FILL:
        return WINTER
    if day in OPENING:
        return FIRST_WEEK
    if day == MINIMUM:
        return SPARSE
    if day in REPLICATION:
        return REPLICA
    if day not in MONTHLY:
        raise ValueError("outside the monthly sample")
    return PRODUCER if day in WAVES[0] + WAVES[1] else ADDITIONAL


CONTROL = "2019-01-10"
# Prior producer paths, including the interrupted and resumed 8 January.
ARCHIVED = {"2019-01-08": (6036229, PAIR, None), **CASES}
PRIOR_TRACES = {
    "2019-01-09": "413fdd527904a9dd267fd2b9eb8af83eafff8b93ffaae9c8e435c7debb7fbced",
    CONTROL: "85aa1b86349d529c088d5c262776c36e8f0555941f843abcd3db4bfaa09d191b",
}


def source(day, job=None):
    if day in ARCHIVED:
        prior, pin, _ = ARCHIVED[day]
        if job is not None and job != prior:
            raise ValueError("wrong January pilot")
        return pin
    return producer(day)


def publish_extract(folder, day):
    file = folder / (day + ".npz")
    sha = digest(file)
    write_text(folder / (day + ".sha256"), f"{sha}  {file.name}\n")
    return sealed(folder, day), sha


def boundary(archive, day, job, checked=None):
    """Bind midnight evidence to the wind and limits used for station validation."""
    record, wind, limits = receipt(archive / f"job-{job}", day, *source(day, job))
    if checked is None:
        # A previously audited draw. Recheck both publications before reusing it.
        if digest(limits) != record["limits"]:
            raise ValueError("changed limits")
        checked = inspect(wind), record["edges"]
    if checked[1] != record["edges"]:
        raise ValueError("changed daily edges")
    path = Path(day + ".boundary.json")
    data = dict(day=day, job=job, checked=checked, wind=record["wind"], limits=record["limits"])
    write_text(path, json.dumps(data, sort_keys=True) + "\n")
    write_text(path.with_suffix(".json.ready"), digest(path) + "\n")


def read(root, archive, day, job):
    if job <= 0:
        raise ValueError("unplanned seasonal case")
    pin = source(day, job)
    work = Path.cwd()
    checked = extract(root, archive, job, day, pin=pin)
    src, sha = publish_extract(work, day)
    if day in CASES and sha != CASES[day][2]:
        raise ValueError("January pilot differs from previous extract")
    with np.load(src) as f:
        if f["recipe"][-1] != pin[0] or f["recipe"][1] != os.environ["STATIONS_SHA"]:
            raise ValueError("wrong recipe or station calendar")
        np.testing.assert_array_equal(
            f["counts"], np.array(os.environ["EXPECTED_COUNTS"].split(","), int)
        )
    folder = work / "trace"
    folder.mkdir()
    os.chdir(folder)
    try:
        reconstruct(root, archive, day, job, pin, src, sha)
        _, trace = publish_extract(folder, day)
    finally:
        os.chdir(work)
    if day in PRIOR_TRACES and trace != PRIOR_TRACES[day]:
        raise ValueError("January trace changed")
    if day in OPENING or day in ARCHIVED or day in JANUARY_FILL:
        boundary(archive, day, job, checked)
        if day == "2019-01-03":
            boundary(archive, "2019-01-04", 6036602)
        if day == "2019-01-14":
            boundary(archive, "2019-01-15", 6036610)
    print("checked forecast and stages", day, job, sha, trace, flush=True)


if __name__ == "__main__":
    read(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]))
