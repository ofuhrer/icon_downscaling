"""Measure elapsed capacity and resource use of synchronized directional GPU replays."""

import ast
from datetime import datetime
from pathlib import Path
from statistics import mean
import sys

from .stream_tail import paths, tail


def allocation(rows, *, gpu=True, hosts=1):
    """Compute actual four-way overlap, makespan and sum of job durations."""
    jobs = {}
    nodes = set()
    for line in rows:
        job, part, state, status, host, start, end, seconds, resources = line.split("|")
        tres = dict(item.split("=") for item in resources.split(","))
        if (
            (part, state, status) != ("normal-shared" if gpu else "pp-long", "COMPLETED", "0:0")
            or (tres["node"], tres["cpu"], tres.get("gres/gpu", "0")) != ("1", "8", str(int(gpu)))
            or job in jobs
        ):
            raise ValueError("unexpected or incomplete allocation")
        a, b = map(datetime.fromisoformat, (start, end))
        if (b - a).total_seconds() != int(seconds):
            raise ValueError("inconsistent UTC accounting")
        nodes.add(host)
        jobs[job] = (a, b, int(seconds))
    if len(nodes) != hosts or len(jobs) != 4:
        raise ValueError("expected four jobs on the specified number of hosts")
    starts, ends, times = zip(*jobs.values(), strict=True)
    overlap = (min(ends) - max(starts)).total_seconds()
    if overlap <= 0:
        raise ValueError("no common overlap")
    span = (max(ends) - min(starts)).total_seconds()
    return {k: v[2] for k, v in jobs.items()}, overlap, span, sum(times)


def profile(lines):
    rows = [line for line in lines if " GP mean max seconds " in line]
    steps = [line.split(maxsplit=3) for line in lines if line.startswith("GP substeps ")]
    if len(rows) != 24 or [int(s[2]) for s in steps] != list(range(1, 25)):
        raise ValueError("expected 24 complete inference profiles")
    warm = [ast.literal_eval(s[3]) for s in steps[1:]]
    return (
        mean(float(r.split()[-1]) for r in rows[1:]),
        mean(s["encode"] for s in warm),
        mean(s["device_distribution"] + s["moments"] for s in warm),
    )


def run(root):
    jobs, overlap, span, total = allocation((root / "jobs").read_text().splitlines())
    log = (root / "times").read_text().splitlines()
    times = {path: int(stamp) for stamp, path in map(str.split, log)}
    if len(times) != len(log):
        raise ValueError("duplicate checkpoint")
    print(
        "job day elapsed close first_wait other_wait warm_station encode device wind_minus_map tail_bound"
    )
    days = []
    for job, seconds in sorted(jobs.items()):
        lines = (root / f"day-{job}.log").read_text().splitlines()
        (header,) = [s for s in lines if s.endswith(f" {job} direction-fresh")]
        day = header.split()[-3][:10].replace("-", "")
        days.append(day)
        if (
            not header.startswith("bdfb2e0d71ff788ed0d63596a8e694054572142c ")
            or "all five station fields identical to CPU 24" not in lines
            or not any(
                s.startswith("verified private transfer and retry ") and s.endswith(f"/job-{job}")
                for s in lines
            )
            or not any(s.startswith("verified 24 packed limit pairs") for s in lines)
        ):
            raise ValueError("missing verification or wrong producer")
        (close,) = [float(s.split()[-1]) for s in lines if s.startswith("launch through close ")]
        wait = [float(s.split()[-1]) for s in lines if s.startswith("directional wait and read ")]
        if len(wait) != 24 or not 0 <= sum(wait) <= close <= seconds:
            raise ValueError("inconsistent wall times")
        weather = (root / f"weather-{job}.log").read_text().splitlines()
        stats = profile(weather)
        wind, _, _, bound, _ = tail([times.pop(p) for p in paths(job, "direction", day)], seconds)
        print(
            job,
            day,
            seconds,
            close,
            wait[0],
            round(sum(wait[1:]), 2),
            *(round(t, 3) for t in stats),
            wind,
            bound,
        )
    if sorted(days) != ["20190108"] * 2 + ["20190109"] * 2 or times:
        raise ValueError("wrong pair of repeats or unused timestamps")
    print(
        "overlap s, elapsed s, GPU-s, simulated days per wall day",
        overlap,
        span,
        total,
        4 * 86400 / span,
    )
    scale = 7305 / (4 * 3600)
    print(
        "20 years at batch rate, node hours, GPU hours, allocated CPU hours",
        span * scale,
        total * scale,
        8 * total * scale,
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]))
