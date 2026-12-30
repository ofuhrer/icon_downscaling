"""Recompute a retained block and verify all delivered variables against serial."""

import os
from pathlib import Path
import sys
from time import monotonic

import netCDF4 as nc
import numpy as np

from .daily_product import published
from .produce import START, HOUR, run


def compare(control, replay, commit, workers):
    path, meta, identity = control
    alt, actual, other = replay
    if identity[1:] != other[1:] or actual != dict(meta, coordinator=commit, workers=workers):
        raise ValueError("different inputs, grid or solver")
    with nc.Dataset(path) as a, nc.Dataset(alt) as b:
        if a.variables.keys() != b.variables.keys():
            raise ValueError("different variables")
        for name, v in a.variables.items():
            w = b[name]
            if (v.dtype, v.dimensions, v.shape) != (w.dtype, w.dimensions, w.shape):
                raise ValueError(f"wrong layout for {name}")
            for i in range(v.shape[0]) if v.ndim == 3 else [Ellipsis]:
                np.testing.assert_array_equal(v[i], w[i], err_msg=f"{name}[{i}]")
        print(
            "all variables identical",
            len(a.variables),
            "peak residual",
            b["max_flux_error"][:].max(),
        )


def replay_day(block, area, workers):
    control = published(block)
    _, meta, _ = control
    n = meta["hours"]
    start = START + (meta["first_hour"] - 1) * HOUR
    commit, hicar = (os.environ[k] for k in ("COORDINATOR_COMMIT", "HICAR_COMMIT"))
    if (
        (area, n, workers) not in (("cha", 2, 2), ("swiss", 24, 6))
        or meta["hicar"] != hicar
        or "workers" in meta
    ):
        raise ValueError("expected a serial development block")
    if (block / "sources").read_text().splitlines()[:3] != [meta["coordinator"], hicar, area]:
        raise ValueError("wrong source")
    for expected in ("published", "verified"):
        tick = monotonic()
        status = run(
            block,
            Path("result"),
            start,
            n,
            commit,
            hicar,
            block / "target.npz",
            direct=True,
            workers=workers,
        )
        if status != expected:
            raise ValueError(f"unexpected restart {status}")
        print(status, round(monotonic() - tick, 3))
    compare(control, published(Path.cwd()), commit, workers)


if __name__ == "__main__":
    replay_day(Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]))
