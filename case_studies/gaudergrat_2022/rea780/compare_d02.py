"""Test D02 or D03 invariance when a finer nest is added, on all 21 saved fields."""
from pathlib import Path
import sys

import numpy as np
from netCDF4 import Dataset, num2date

from check_child import FIELDS
from nest500 import D02_UUID, D03_UUID, require


def compare(reference, run, label="child"):
    start, uuid = {"child": (40, D02_UUID), "inner": (70, D03_UUID)}[label]
    for folder in (reference, run):
        require((folder / "FINISHED").is_dir(), folder)
    count = total = unequal = 0
    for minute in range(start, 121, 10):
        file = f"{label}_00{minute // 60:02}{minute % 60:02}00.nc"
        with Dataset(reference / "out" / file) as a, Dataset(run / "out" / file) as b:
            require(a.uuidOfHGrid.lower() == b.uuidOfHGrid.lower() == uuid, file)
            t, u = a["time"], b["time"]
            require(num2date(t[0], t.units) == num2date(u[0], u.units), file)
            for key in FIELDS:
                x, y = a[key][:], b[key][:]
                require(x.shape == y.shape and x.dtype == y.dtype and
                        not np.ma.count_masked(x) and not np.ma.count_masked(y) and
                        np.isfinite(x).all() and np.isfinite(y).all(), (file, key))
                n = np.count_nonzero(x.data != y.data)
                if n:
                    print(file, key, n, "max abs", np.max(np.abs(x.data - y.data)))
                unequal += n
                total += x.size
                count += 1
        print(minute, count, "fields", total, "values", unequal, "unequal", flush=True)
    require(count == (130 - start) // 10 * len(FIELDS) and unequal == 0, f"{label} differs from control")


if __name__ == "__main__":
    compare(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:])
