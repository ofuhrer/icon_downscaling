"""Measure parent drift against a separate REA-L-CH1 run over two hours."""
from pathlib import Path
import sys

import numpy as np

from check_case import sample
from verify import FIELDS, fields


def compare(control, run, coords=None):
    n_fields = unequal = 0
    if coords is not None:
        with np.load(coords) as grid:
            lon, lat = grid["lon"], grid["lat"]
        x = 111.2 * (lon - 9.797038053) * np.cos(np.radians(46.856781515))
        y = 111.2 * (lat - 46.856781515)
        local = (np.abs(x) <= 16) & (np.abs(y) <= 16)
        if local.shape != (1147980,) or not local.any():
            raise ValueError("invalid CH1 coordinates")
        print("32 km square", local.sum(), "cells, extra columns are local MAE, local max, global peak lon/lat")
    for minutes in range(10, 121, 10):
        hhmm = f"{minutes // 60:02d}{minutes % 60:02d}"
        key = "20220502" + hhmm
        file = "out/lffm00" + hhmm + "00"
        a, b = (fields(folder / file, key) for folder in (control, run))
        if minutes % 60 == 0:
            for values, folder in ((a, control), (b, run)):
                for (_, name, level), arr in sample(folder / file, 20220502, [minutes // 60]).items():
                    values[f"{name}_{level}"] = arr
        for var in sorted(a):
            delta = np.abs(a[var] - b[var])
            if not np.isfinite(delta).all():
                raise ValueError((key, var))
            extra = ()
            if coords is not None:
                i = delta.argmax()
                extra = (delta[local].mean(), delta[local].max(), lon[i], lat[i])
            print(key, var, np.count_nonzero(delta), delta.mean(), delta.max(), *extra, flush=True)
            n_fields += 1
            unequal += np.count_nonzero(delta)
    if n_fields != 12 * len(FIELDS) + 14:
        raise ValueError(n_fields)
    print("fields", n_fields, "values", n_fields * 1147980, "unequal", unequal)


if __name__ == "__main__":
    compare(*(Path(p) for p in sys.argv[1:]))
