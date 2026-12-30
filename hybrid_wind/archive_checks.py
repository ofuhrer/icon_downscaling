"""Cheap input and workspace checks on a compute node. Does not retrieve fields."""

from datetime import timedelta
from pathlib import Path
import sys

import numpy as np

from .cycle import regimes
from .produce import START, STOP, HOUR, digest


def check(path):
    n = (STOP - START) // HOUR
    ends = [START + timedelta(hours=h) for h in range(1, n + 1)]
    vals = regimes(path, ends)
    if len(vals) != 7 or any(v.shape != (n,) or not np.isfinite(v).all() for v in vals.values()):
        raise ValueError("invalid regime coverage")
    print("weather regimes", len(vals), len(ends), ends[0], ends[-1], digest(path))


def sizes(folder):
    groups = {}
    for file in folder.rglob("*"):
        if file.is_symlink() or not file.is_file():
            continue
        key = file.relative_to(folder).parts[0] if file.parent != folder else file.suffix
        groups[key] = groups.get(key, 0) + file.stat().st_size
    print(folder.name, sum(groups.values()), groups)


if __name__ == "__main__":
    check(Path(sys.argv[1]))
    for arg in sys.argv[2:]:
        path = Path(arg)
        if not path.is_dir():
            raise ValueError(path)
        sizes(path)
        if (path / "sample.npz.ready").is_file():
            print(path.name, digest(path / "sample.npz"))
