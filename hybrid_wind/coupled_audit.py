"""Read only durable GPU and CPU pilots. Recheck their inputs, fields and midnight join."""

from datetime import datetime
from pathlib import Path
import sys

from .corridor_stream_audit import PACKED, check, receipt
from .corridor_stream_sites import PAIR
from .corridor_window_audit import midnight
from .stream_day import compare

CPU = {"2019-01-08": 6036229, "2019-01-09": 6036230}


def same_inputs(cpu, trial):
    """Allow only the driver revision and the revision-dependent target hash to change."""
    (a, aid), past = cpu
    (b, bid), future = trial
    inputs = list(a["inputs"])
    if len(inputs) != 30 or len(b["inputs"]) != 30:
        raise ValueError("wrong daily input count")
    inputs[26] = b["inputs"][26]
    if (
        aid[1:] != bid[1:]
        or past != future
        or dict(a, coordinator=b["coordinator"], inputs=inputs) != b
    ):
        raise ValueError("changed grid, quality flags, forcing, or weather edges")


def day_check(root, day, job, revision, manifest, *, device):
    archived = root / f"job-{CPU[day]}"
    new = root / f"job-{job}"
    original = check(archived, day, *PAIR)
    trial = check(new, day, revision, manifest, device=device)
    same_inputs(original, trial)
    base, old, _ = receipt(archived, day, *PAIR)
    rec, path, _ = receipt(new, day, revision, manifest)
    if (
        base["recipe"][:-1] != rec["recipe"][:-1]
        # 2a1b371 predates the packed receipt field. Both actual files
        # are hashed against PACKED[day] inside check() above.
        or PACKED[day] != rec["packed"]
        or base["recipe"][-1] != PAIR[0]
        or rec["recipe"][-1] != revision
    ):
        raise ValueError("changed station recipe or packed grids")
    compare(path, old, 24, device=device)
    print("checked all 14 variables against durable CPU", day, job, flush=True)
    return trial


def run(root, revision, manifest, *jobs):
    if len(jobs) == 1:
        day_check(root, "2019-01-09", jobs[0], revision, manifest, device=False)
    elif len(jobs) == 2:
        first, second = [
            day_check(root, d, j, revision, manifest, device=True)
            for d, j in zip(CPU, jobs, strict=True)
        ]
        midnight(first, second, datetime(2019, 1, 9))
        print("verified two GPU days including the shared midnight and weather halos")
    else:
        raise ValueError("expected one fresh CPU job or the two GPU jobs")


if __name__ == "__main__":
    run(Path(sys.argv[1]), *sys.argv[2:])
