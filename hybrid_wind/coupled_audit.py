"""Read only durable GPU and CPU pilots. Recheck their inputs, fields and midnight join."""

from datetime import datetime
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .produce import digest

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


def differences(a, b):
    fields = set(a.ncattrs()) | set(b.ncattrs())
    return sorted(
        k
        for k in fields
        if k not in a.ncattrs()
        or k not in b.ncattrs()
        or not np.array_equal(a.getncattr(k), b.getncattr(k))
    )


def identical_arrays(first, second):
    """Compare raw values including fill codes, without unpacking, one hour at a time."""
    with nc.Dataset(first) as a, nc.Dataset(second) as b:
        if set(a.variables) != set(b.variables):
            raise ValueError("different variables")
        a.set_auto_maskandscale(False)
        b.set_auto_maskandscale(False)
        print(first.name, "changed global attributes", differences(a, b), flush=True)
        for name, v in a.variables.items():
            w = b[name]
            if (v.dtype, v.shape, v.dimensions) != (w.dtype, w.shape, w.dimensions) or differences(
                v, w
            ):
                raise ValueError(f"changed variable metadata {name}")
            for i in range(v.shape[0]) if v.dimensions[:1] == ("time",) else [Ellipsis]:
                if v[i].tobytes() != w[i].tobytes():
                    raise ValueError(f"changed raw data {name} at {i}")
        print(len(a.variables), "raw variables identical", flush=True)


def repeats(root, revision, manifest, jobs):
    if len(set(jobs)) != 4:
        raise ValueError("expected distinct repetitions")
    for day, i in zip(CPU, (0, 1), strict=True):
        a, b = [receipt(root / f"job-{jobs[j]}", day, revision, manifest) for j in (i, i + 2)]
        for rec, wind, limits in (a, b):
            if digest(wind) != rec["wind"] or digest(limits) != rec["limits"]:
                raise ValueError("unverified files")
        print(day, "changed receipt fields", sorted(k for k in a[0] if a[0][k] != b[0][k]))
        identical_arrays(a[1], b[1])
        identical_arrays(a[2], b[2])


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
    elif len(jobs) == 4:
        repeats(root, revision, manifest, jobs)
    else:
        raise ValueError("expected a CPU job, one GPU pair or two GPU pairs")


if __name__ == "__main__":
    run(Path(sys.argv[1]), *sys.argv[2:])
