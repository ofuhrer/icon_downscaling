"""Independently read the projected 2019 candidate and verify its forcing across midnight."""

from datetime import datetime
from pathlib import Path
import sys

import numpy as np

from .audit import inspect
from .corridor_readback import run
from .corridor_window import select, STORM
from .daily import sealed
from .edges import compare, edges
from .produce import START, HOUR
from .retain_holdout import HICAR

REV = "4d65534a3db0d79943f085c479832d74ea8bdb19"
PILOT = (6036130, "00e5333b2cec860a98b8270bf32aee5c205694520644a9bcde6ed495cbdd2713")
JOBS = {STORM: 6036131, "2019-01-08": 6036132, "2019-07-07": 6036133}


def midnight(left, right, day):
    (a, aid), past = left
    (b, bid), future = right
    first = 1 + (day - START) // HOUR
    if (
        aid != bid
        or a["first_hour"] != first - 24
        or b["first_hour"] != first
        or a["inputs"][0] != b["inputs"][0]
        or a["inputs"][-3:] != b["inputs"][-3:]
        or a["inputs"][25] != b["inputs"][1]
        or any(
            m["hours"] != 24 or m["kind"] != "bounded_trial" or m.get("forcing") != "direct"
            for m in (a, b)
        )
    ):
        raise ValueError("incompatible projected days")
    compare(past, future)


def audit(root, archive):
    cases = {}
    records = {}
    for day, job in JOBS.items():
        case, _ = select(root, archive, day)
        cases[day] = case
        work = root / f"hybrid/check-{job}"
        if (work / "sources").read_text().splitlines() != [REV, HICAR, day, "day"]:
            raise ValueError("unexpected producer")
        (wind,) = (work / "result").glob("*.nc")
        cycle = root / f"data/cycle-{case[0]}"
        with np.load(sealed(cycle, "cycle")) as a:
            records[day] = (inspect(wind), edges(a, datetime.fromisoformat(day)))
    midnight(records["2019-01-08"], records[STORM], datetime.fromisoformat(STORM))
    print("verified midnight forcing endpoint and predictor halos", flush=True)
    run(root, jobs=JOBS, cases=cases, revision=REV, pilots={STORM: PILOT})


if __name__ == "__main__":
    audit(Path(sys.argv[1]), Path(sys.argv[2]))
