"""Link Slurm CPU allocations and verified file sizes to the national pilot extracts."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .daily import sealed
from .produce import START, STOP, digest
from .retain_holdout import HICAR
from .season_read import ADDITIONAL, PRODUCER, REPLICA, SPARSE, FIRST_WEEK, WINTER, producer
from .season_sample import (
    MINIMUM,
    MONTHLY,
    REPLICATION,
    REPLICA_BATCHES,
    CONTINUOUS,
    OPENING,
    WINTER_WINDOWS,
    JANUARY_FILL,
)

READERS = {
    WINTER: (
        "cdd79cbd97561e7b019238415a178b78c286f466",
        "e91327cc1bbb9be8897f7525905da0b9e48af7ff909983829ef0c60db3fba374",
    ),
    FIRST_WEEK: (
        "857646f4025284ef18d3b68084ae38ca507cd1cb",
        "a278f35a248d1f17248e24e845adee1af22a3ad625aac64683b483d19dbee713",
    ),
    PRODUCER: (
        "5c30018000e48d9a2d9f4e4e99fa7178435a459e",
        "fad449977ea63ba49b2f30085ab474abdd50046b0ef926a788d68909066adc84",
    ),
    ADDITIONAL: (
        "4cd6bff96acb365261ccd1551a2efc19d923135f",
        "8b8e4e5831fbd5936cf63c8d0e04960c3bba3b9298c375676adbaee20b6bf70a",
    ),
    REPLICA: (
        "89f8d6196fb4af16474d37fec2c1c61e609b7c10",
        "f0205ad352264e2ed054138b25ce810478b2a9e613d6c787a65446459c693e6a",
    ),
    SPARSE: (
        "588f697c939d07768c5359bcf9a16b9debde28f0",
        "2c78fd72f0f19d863ea2d1c6e4f49ebfe1a76bf2047d9007009f6e0ce59b1331",
    ),
}
ARCHIVE_DAYS = (STOP - START).days


def allocations(lines):
    jobs = {}
    for line in lines:
        job, state, partition, code, seconds, cpus, node, tres, start, end = line.split("|")
        job = int(job)
        if (
            job in jobs
            or (state, partition, code) != ("COMPLETED", "pp-long", "0:0")
            or int(seconds) <= 0
            or int(cpus) not in (4, 8)
            or "gpu" in tres
            or not node.startswith("nid")
            or "node=1" not in tres.split(",")
            or np.datetime64(end) - np.datetime64(start) != np.timedelta64(int(seconds), "s")
        ):
            raise ValueError(f"invalid CPU accounting record {job}")
        jobs[job] = dict(seconds=int(seconds), cpus=int(cpus), node=node, start=start, end=end)
    return jobs


def audit_log(log, day, job, wind, limits, site_sha, trace_sha):
    def single(prefix):
        (record,) = [line for line in log if line.startswith(prefix)]
        return record[len(prefix) :].split()

    if [day + " " + wind + " " + limits] != [
        s for s in log if s.startswith(day + " ") and len(s.split()) == 3
    ] or single("checked forecast and stages ") != [day, str(job), site_sha, trace_sha]:
        raise ValueError("wrong daily product or station readback")
    w, lim, r = single("wind bytes, limit bytes, max residual ")
    if min(int(w), int(lim)) <= 0 or not 0 <= float(r) <= 1e-9:
        raise ValueError("invalid size or mass residual")
    return dict(wind=int(w), limits=int(lim), residual=float(r))


def case(folder, sources, logs, jobs):
    reader = int(sources.parent.name.split("-")[1])
    rev, hicar, manifest, day, job, station, counts = sources.read_text().splitlines()
    job = int(job)
    src = sealed(folder, day)
    trace = sealed(folder / "trace", day)
    if (
        hicar != HICAR
        or READERS[producer(day)] != (rev, manifest)
        or jobs[job]["cpus"] != 8
        or jobs[reader]["cpus"] != 4
        or jobs[reader]["start"] < jobs[job]["end"]
    ):
        raise ValueError("wrong producer and reader pair")
    with np.load(src) as f, np.load(trace) as t:
        if (
            producer(day) != (f["revision"], f["manifest"])
            or f["recipe"][1] != station
            or t["site_sha"] != digest(src)
        ):
            raise ValueError("wrong source pin")
        np.testing.assert_array_equal(f["counts"], np.array(counts.split(","), int))
        np.testing.assert_array_equal(f["ending_utc"], np.datetime64(day, "h") + np.arange(1, 25))
        (file,) = logs.glob(f"net-driver-{rev[:7]}/*-{reader}.log")
        sizes = audit_log(
            file.read_text().splitlines(),
            day,
            job,
            str(f["product_sha"]),
            str(f["limits_sha"]),
            digest(src),
            digest(trace),
        )
    return dict(
        day=day, job=job, reader=reader, **jobs[job], read_s=jobs[reader]["seconds"], **sizes
    )


def report(d):
    """Show measured allocations and straight-line archive equivalents separately."""
    mean = d[["seconds", "read_s", "wind", "limits"]].mean()
    return dict(
        days=len(d),
        cpu_h=sum(d.seconds) * 8 / 3600,
        check_h=sum(d.read_s) * 4 / 3600,
        seconds=mean.seconds,
        read_s=mean.read_s,
        wind_bytes=sum(d.wind),
        limit_bytes=sum(d.limits),
        max_residual=d.residual.max(),
        archive_cpu_h=mean.seconds * 8 * ARCHIVE_DAYS / 3600,
        archive_check_h=mean.read_s * 4 * ARCHIVE_DAYS / 3600,
        archive_wind_tb=mean.wind * ARCHIVE_DAYS / 1e12,
        archive_limits_tb=mean.limits * ARCHIVE_DAYS / 1e12,
    )


def run(h, logs, mode):
    folder, dates = {
        **{key: ("opening", OPENING.intersection(days)) for key, days in CONTINUOUS.items()},
        **{
            key: ("winter", JANUARY_FILL.intersection(days)) for key, days in WINTER_WINDOWS.items()
        },
        "2019": ("season", MONTHLY),
        "2023": ("replica", REPLICATION),
        "eight": ("replica", REPLICA_BATCHES[0] + REPLICA_BATCHES[1]),
        "minimum": ("low", [MINIMUM]),
    }[mode]
    folder = h / (folder + "-results")
    jobs = allocations((logs / "jobs.txt").read_text().splitlines())
    cases = [
        case(folder, p, logs, jobs)
        for p in folder.glob("season-*/sources")
        if p.read_text().splitlines()[3] in dates
    ]
    d = pd.DataFrame(cases).sort_values("day")
    if (
        sorted(d.day) != sorted(dates)
        or set(d.job) | set(d.reader) != set(jobs)
        or len(jobs) != 2 * len(d)
    ):
        raise ValueError("missing or duplicate days or jobs")
    # Count simultaneous producers in this draw only. Other users' loads are unknown.
    d["concurrent"] = [
        int(((d.start < end) & (d.end > start) & (d.node == node)).sum())
        for start, end, node in zip(d.start, d.end, d.node, strict=True)
    ]
    d.to_csv("days.csv", mode="x", index=False)
    groups = {"all": report(d)}
    if d.concurrent.nunique() > 1:
        groups.update({f"overlap_{k}": report(a) for k, a in d.groupby("concurrent")})
    table = pd.DataFrame(groups)
    if mode in ("minimum", "eight") or mode in CONTINUOUS or mode in WINTER_WINDOWS:
        table = table.loc[~table.index.str.startswith("archive_")]
    table.to_csv("cost.csv", mode="x")
    print(table.to_string(float_format=lambda x: f"{x:.6g}"))


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
