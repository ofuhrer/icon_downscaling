"""Measure parent drift against a separate REA-L-CH1 run over two hours."""
from pathlib import Path
import sys

import numpy as np

from check_case import sample
from verify import FIELDS, fields


def compare(control, run):
    n_fields = unequal = 0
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
            print(key, var, np.count_nonzero(delta), delta.mean(), delta.max(), flush=True)
            n_fields += 1
            unequal += np.count_nonzero(delta)
    if n_fields != 12 * len(FIELDS) + 14:
        raise ValueError(n_fields)
    print("fields", n_fields, "values", n_fields * 1147980, "unequal", unequal)


if __name__ == "__main__":
    compare(Path(sys.argv[1]), Path(sys.argv[2]))
