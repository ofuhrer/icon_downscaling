"""Compare a short prefix or whole day to an existing eight-CPU national solve."""

from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .daily_product import published
from .holdout import SOURCE
from .produce import digest
from .retain_holdout import HICAR


def inputs(base, trial, n):
    if base["hours"] != 24 or n not in (1, 24) or len(base["inputs"]) != 30:
        raise ValueError("expected first hour or complete reference day")
    expected = dict(base, hours=n)
    if n == 1:
        for key in ("lag_fill", "context_count"):
            expected[key] = base[key][:1]
        # The short target .npz has a different time dimension. Compare its arrays below.
        expected["inputs"] = base["inputs"][:3] + [trial["inputs"][3]] + base["inputs"][-3:]
    if trial != expected:
        raise ValueError("mismatched solver inputs")


def variables(path, other, n, offset=0):
    with nc.Dataset(path) as a, nc.Dataset(other) as b:
        if set(a.variables) != set(b.variables):
            raise ValueError("different variables")
        for name, v in a.variables.items():
            w = b[name]
            if (v.dtype, v.dimensions) != (w.dtype, w.dimensions):
                raise ValueError(f"different layout for {name}")
            times = range(n) if v.dimensions[:1] == ("time",) else [Ellipsis]
            for i in times:
                row = i + offset if i is not Ellipsis else i
                np.testing.assert_array_equal(v[row], w[i], err_msg=f"{name}[{i}]")
        print(
            "exact variables, hours, peak residual",
            len(b.variables),
            n,
            b["max_flux_error"][:].max(),
        )


def compare(reference, n):
    path, base, identity = published(reference)
    other, trial, fresh = published(Path.cwd())
    if fresh != identity or identity[:2] != (SOURCE, HICAR):
        raise ValueError("different grid, method or source pins")
    inputs(base, trial, n)
    if n == 1:
        with np.load(reference / "target.npz") as a, np.load("target.npz") as b:
            if set(a) != set(b) or digest(reference / "target.npz") != base["inputs"][26]:
                raise ValueError("wrong reference target")
            if digest(Path("target.npz")) != trial["inputs"][3]:
                raise ValueError("wrong trial target")
            for k in a:
                x = a[k]
                if k in ("lag_fill", "context_count", "ending_utc", "speed_m_s"):
                    x = x[:1]
                np.testing.assert_array_equal(x, b[k])
    variables(path, other, n)
    sha = digest(other)
    print("trial digest, whole file identical", sha, n == 24 and sha == digest(path))


if __name__ == "__main__":
    compare(Path(sys.argv[1]), int(sys.argv[2]))
