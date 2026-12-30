"""Independent readback of an LV95 day, optionally paired with a held-out hour."""

from datetime import datetime, timedelta
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import inspect
from .produce import START, HOUR


def check(product, start, withheld=None):
    meta, identity = inspect(product)
    if (
        meta.get("forcing") != "direct"
        or meta["hours"] != 24
        or start.hour != 0
        or meta["first_hour"] != (start - START) // HOUR + 1
        or meta["kind"] != "operational_mlwind"
    ):
        raise ValueError("expected an operational LV95 day at 00 UTC")
    with nc.Dataset(product) as f:
        np.testing.assert_array_equal(field(f["x"]), np.arange(2474125, 2844000, 250))
        np.testing.assert_array_equal(field(f["y"]), np.arange(1059125, 1324000, 250))
        np.testing.assert_array_equal(field(f["time"]), meta["first_hour"] + np.arange(24))
        support = field(f["station_support"])
        if f.epsg != 2056 or support.min() != 0 or support.max() != 1:
            raise ValueError("wrong grid or support")
        full = support == 1
        reference = None
        if withheld is not None:
            other, match = inspect(withheld)
            i = other["first_hour"] - meta["first_hour"]
            if (
                match != identity
                or other["kind"] != "withheld_mlwind"
                or other["hours"] != 1
                or not 0 <= i < 24
                or meta["inputs"][0] != other["inputs"][0]
                or meta["inputs"][i + 1 : i + 3] != other["inputs"][1:3]
                or meta["inputs"][-3:] != other["inputs"][-3:]
            ):
                raise ValueError("incompatible holdout comparison")
            with nc.Dataset(withheld) as g:
                np.testing.assert_array_equal(field(g["station_support"]), support)
                reference = field(g["speed"], 0)
        prev = None
        lo, hi, peak, change = float("inf"), 0, 0, float("inf")
        for j in range(24):
            speed, u, v = (field(f[k], j) for k in ("speed", "u", "v"))
            if speed.min() < 0 or (np.hypot(u, v) > speed + 2e-5).any():
                raise ValueError("invalid scalar or vector")
            if prev is not None:
                change = min(change, abs(speed - prev).mean())
            if reference is not None and i == j:
                delta = abs(speed[full] - reference[full])
                print(
                    "posterior sensitivity over full support",
                    len(delta),
                    delta.mean(),
                    np.quantile(delta, [0.95, 0.99]),
                    delta.max(),
                )
            prev = speed
            lo = min(lo, speed.min())
            if speed.max() > hi:
                hi = speed.max()
                row, col = np.unravel_index(speed.argmax(), speed.shape)
                peak = (start + timedelta(hours=j + 1), int(f["x"][col]), int(f["y"][row]))
        residual = field(f["max_flux_error"])
        if change == 0 or not (0 <= residual.min() <= residual.max() <= 1e-8):
            raise ValueError("frozen field or poor mass closure")
        print(
            "range",
            lo,
            hi,
            "peak",
            peak,
            "minimum consecutive map MAE",
            change,
            "max residual",
            residual.max(),
        )
    print("bytes", product.stat().st_size, "TB for 7305 days", product.stat().st_size * 7305 / 1e12)


if __name__ == "__main__":
    check(
        Path(sys.argv[1]),
        datetime.fromisoformat(sys.argv[2]),
        Path(sys.argv[3]) if len(sys.argv) > 3 else None,
    )
