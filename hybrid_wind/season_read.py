"""Audit one seasonal forecast and reconstruct the speed and vector before projection."""

import os
from pathlib import Path
import sys

import numpy as np

from .corridor_stages import CASES, reconstruct
from .corridor_stream_sites import extract
from .daily import sealed
from .produce import digest
from .publish import write_text
from .season_sample import WAVES, MONTHLY, REPLICATION, MINIMUM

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


def producer(day):
    if day == MINIMUM:
        return SPARSE
    if day in REPLICATION:
        return REPLICA
    if day not in MONTHLY:
        raise ValueError("outside the monthly sample")
    return PRODUCER if day in WAVES[0] + WAVES[1] else ADDITIONAL


CONTROL = "2019-01-10"


def publish_extract(folder, day):
    file = folder / (day + ".npz")
    sha = digest(file)
    write_text(folder / (day + ".sha256"), f"{sha}  {file.name}\n")
    return sealed(folder, day), sha


def read(root, archive, day, job):
    if day == CONTROL:
        prior, pin, expected = CASES[day]
        if prior != job:
            raise ValueError("wrong January pilot")
    elif job > 0:
        pin = producer(day)
    else:
        raise ValueError("unplanned seasonal case")
    work = Path.cwd()
    extract(root, archive, job, day, pin=pin)
    src, sha = publish_extract(work, day)
    if day == CONTROL and sha != expected:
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
    if (
        day == CONTROL
        and trace != "85aa1b86349d529c088d5c262776c36e8f0555941f843abcd3db4bfaa09d191b"
    ):
        raise ValueError("January trace changed")
    print("checked forecast and stages", day, job, sha, trace, flush=True)


if __name__ == "__main__":
    read(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]))
