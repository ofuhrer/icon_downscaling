"""Measure parent drift against a separate REA-L-CH1 run over two hours."""
from pathlib import Path
import sys

import numpy as np

from verify import FIELDS, fields


def compare(control, run):
    for minutes in range(10, 121, 10):
        hhmm = f"{minutes // 60:02d}{minutes % 60:02d}"
        key = "20220502" + hhmm
        file = "out/lffm00" + hhmm + "00"
        a, b = (fields(folder / file, key) for folder in (control, run))
        for var in sorted(FIELDS):
            delta = np.abs(a[var] - b[var])
            if not np.isfinite(delta).all():
                raise ValueError((key, var))
            print(key, var, np.count_nonzero(delta), delta.mean(), delta.max(), flush=True)


if __name__ == "__main__":
    compare(Path(sys.argv[1]), Path(sys.argv[2]))
