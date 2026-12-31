"""Bound further wind-only savings from existing streaming checkpoint timestamps."""

from datetime import datetime, timedelta
from pathlib import Path
import sys

# Execution type and starting UTC date. Only fresh concurrent jobs are comparable here.
RUNS = {
    6035782: ("cpu8", "20190109"),
    6035783: ("remap", "20190109"),
    6035871: ("cpu6", "20190108"),
    6035872: ("cpu8", "20190108"),
    6035710: ("remap", "20190108"),
    6035941: ("balance", "20190108"),
    6035895: ("cpu6", "20190707"),
    6035896: ("cpu8", "20190707"),
    6035762: ("remap", "20190707"),
    6035943: ("balance", "20190707"),
    6036230: ("direction", "20190109"),
    6036239: ("direction", "20190110"),
}


def paths(job, kind, day):
    start = datetime.strptime(day, "%Y%m%d")
    endpoints = [start + timedelta(hours=i) for i in range(25)]
    cycle = f"data/cycle-{job}"
    block = f"hybrid/block-{job}"
    state = "candidate" if kind == "direction" else "posterior"
    return [
        *(f"{block}/{t:%Y%m%dT%H%M%S}.npz.ready" for t in endpoints),
        *(f"{cycle}/maps/{t:%Y-%m-%dT%H%M%S}.npz.ready" for t in endpoints[1:]),
        f"{cycle}/{state}.sha256",
        f"{block}/target.npz.ready",
    ]


def tail(times, seconds):
    # Both producers exit before the final target is bound to the wind file.
    if len(times) != 51 or seconds <= 0:
        raise ValueError("expected one fresh day")
    wind = times[:25]
    maps = times[25:49]
    inference, target = times[-2:]
    if (
        maps != sorted(maps)
        or wind != sorted(wind)
        or inference < maps[-1]
        or target < max(inference, wind[-1])
        or target - min(times) > seconds
    ):
        raise ValueError("inconsistent producer milestones")
    # One second allowance for integer timestamps from stat.
    bound = target - max(inference, wind[-1]) + 1
    return (
        wind[-1] - maps[-1],
        maps[-1] - maps[0],
        inference - maps[-1],
        bound,
        round(100 * bound / seconds, 2),
    )


def run(root):
    rows = {}
    for line in (root / "jobs").read_text().splitlines():
        j, partition, state, duration, cores = line.split("|")
        kind = RUNS[int(j)][0]
        gpu = kind in ("remap", "balance")
        if (partition, state, int(cores)) != (
            "normal-shared" if gpu else "pp-long",
            "COMPLETED",
            6 if kind == "cpu6" else 8,
        ) or int(j) in rows:
            raise ValueError("unexpected allocation")
        rows[int(j)] = int(duration)
    times = {}
    for line in (root / "times").read_text().splitlines():
        stamp, path = line.split()
        if path in times:
            raise ValueError("duplicate checkpoint")
        times[path] = int(stamp)
    print("job mode date seconds wind_minus_map map_span finalization tail_bound percent")
    for j, (kind, day) in RUNS.items():
        stamps = [times.pop(p) for p in paths(j, kind, day)]
        print(j, kind, day, rows[j], *tail(stamps, rows[j]))
    if times:
        raise ValueError("unexpected files")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
