"""Bind a 2020 cross-site evaluation posterior to a native-grid block."""

from datetime import datetime, timedelta
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .produce import digest
from .replay import save


def build(source, withheld, start, output):
    with np.load(withheld) as ml, nc.Dataset(source) as f:
        end = start + timedelta(hours=1)
        if not 1 <= int(ml["hour"]) <= 8784 or end != datetime(2020, 1, 1) + timedelta(
            hours=int(ml["hour"])
        ):
            raise ValueError("wrong evaluation interval")
        if (
            f.epsg != 2056
            or len(ml["excluded"]) != 83
            or len(ml["context"]) != 685
            or (set(ml["excluded"]) & set(ml["context"]))
        ):
            raise ValueError("invalid lattice or exclusion")
        for k in ("x", "y"):
            np.testing.assert_array_equal(f[k][:], ml[k])
        save(
            output,
            speed_m_s=ml["speed"][None],
            support=np.asarray(f["support"][:], dtype="f4"),
            conditioning="withheld_mlwind",
            domain_sha256=digest(source),
            withheld_sha256=digest(withheld),
            ending_utc=np.array([end], dtype="datetime64[s]"),
            lag_fill=np.array([0]),
            context_count=ml["context_count"].reshape(1),
            context=ml["context"],
            excluded=ml["excluded"],
        )


if __name__ == "__main__":
    build(
        Path("domain.nc"),
        Path(sys.argv[1]),
        datetime.fromisoformat(sys.argv[2]),
        Path("target.npz"),
    )
