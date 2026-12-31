"""Compare two placements of four concurrent, fresh CPU days on different dates."""

from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean
import sys

from .season_sample import WAVES
from .stream_capacity import allocation
from .stream_tail import paths, tail


def series(lines, prefix, ends):
    """Return the final timer from each hourly line in exact end-time order."""
    rows = [s.removeprefix(prefix).split() for s in lines if s.startswith(prefix)]
    if [r[0] for r in rows] != ends:
        raise ValueError("missing or misordered hourly profile")
    return [float(r[-1]) for r in rows]


def profile(root, day, job, seconds, stamps):
    lines = (root / f"day-{job}.log").read_text().splitlines()
    weather = (root / f"weather-{job}.log").read_text().splitlines()
    (header,) = [s for s in lines if s.endswith(f" {day}T00 {job} direction-pilot")]
    if (
        not header.startswith("28f837200e4a802bca498477b3ae28991f1a091f ")
        or not any(s.startswith("verified 24 packed limit pairs") for s in lines)
        or not any(
            s.startswith("verified private transfer and retry ") and s.endswith(f"/job-{job}")
            for s in lines
        )
    ):
        raise ValueError("wrong or incomplete pilot")
    ends = [(datetime.fromisoformat(day) + timedelta(hours=i)).isoformat() for i in range(1, 25)]
    (close,) = [float(s.split()[-1]) for s in lines if s.startswith("launch through close ")]
    waits = series(lines, "directional wait and read ", ends)
    wind = series([s for s in lines if s.startswith("2019-")], "", ends)
    station = series([s for s in weather if " GP mean max seconds " in s], "", ends)
    stores = series(
        [s for s in weather if " prep GP taper features trees store seconds " in s], "", ends
    )
    if (
        not 0 < sum(waits) <= sum(wind) <= close <= seconds
        or not 0 < sum(stores) < sum(station) <= close
    ):
        raise ValueError("inconsistent elapsed times")
    keys = paths(job, "direction", day.replace("-", ""))
    delta, _, _, bound, _ = tail([stamps.pop(p) for p in keys], seconds)
    return (
        close,
        waits[0],
        sum(waits[1:]),
        mean(station[1:]),
        mean(stores[1:]),
        mean(wind[1:]) - mean(waits[1:]),
        delta,
        bound,
    )


def run(root, wave):
    hosts = (1, 4)[wave]
    jobs, overlap, span, total = allocation(
        (root / "jobs").read_text().splitlines(), gpu=False, hosts=hosts
    )
    times = (root / "times").read_text().splitlines()
    stamps = {p: int(t) for t, p in map(str.split, times)}
    if len(stamps) != len(times):
        raise ValueError("duplicate checkpoint")
    print(
        "job day seconds close first_wait later_wait warm_station store wind_minus_wait endpoint_minus_map tail_bound"
    )
    for job, day in zip(sorted(jobs), WAVES[wave], strict=True):
        stats = profile(root, day, job, jobs[job], stamps)
        print(job, day, jobs[job], *(round(x, 3) for x in stats))
    if stamps:
        raise ValueError("unused timestamps")
    print(
        "hosts, overlap s, elapsed s, allocated CPU-h, days/wall day, scaled CPU-h",
        hosts,
        overlap,
        span,
        total * 8 / 3600,
        4 * 86400 / span,
        total * 8 / 3600 * 7305 / 4,
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]), {"first": 0, "second": 1}[sys.argv[2]])
