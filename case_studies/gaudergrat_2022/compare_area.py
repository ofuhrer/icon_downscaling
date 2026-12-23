"""Conservative averages on the same 250 m square footprints for all HICAR runs."""

from pathlib import Path
from itertools import combinations
import argparse

import numpy as np
import pandas as pd


def overlap(axis, dx, width):
    # Include partial boundary cells but never extrapolate outside the core.
    assert np.all(np.diff(axis) == dx) and width % 250 == 0
    dest = np.arange(-width / 2, width / 2, 250)[:, None]
    left = np.maximum(dest, axis[None, :] - dx / 2)
    right = np.minimum(dest + 250, axis[None, :] + dx / 2)
    weights = np.maximum(right - left, 0) / 250
    np.testing.assert_allclose(weights.sum(axis=1), 1)
    return weights


def average(core):
    time = core["time"]
    keep = ((43200 <= time) & (time <= 75600)) | ((115200 <= time) & (time <= 147600))
    w = overlap(core["axis8"], int(core["dx"]), 8000)
    u, v = core["u10"][keep], core["v10"][keep]
    fields = dict(speed=w @ np.hypot(u, v) @ w.T, u=w @ u @ w.T, v=w @ v @ w.T)
    return dict(crs=str(core["crs"]), t=time[keep], **fields)


def compare(a, b):
    if a["crs"] != b["crs"]:
        raise ValueError("different grid projections")
    rows = []
    for day, start in [(2, 43200), (3, 115200)]:
        t = np.arange(start, start + 32401, 300)
        if not (np.isin(t, a["t"]).all() and np.isin(t, b["t"]).all()):
            continue
        ai = np.searchsorted(a["t"], t)
        bi = np.searchsorted(b["t"], t)
        for width in [8000, 2000]:
            n = width // 500
            sl = slice(16 - n, 16 + n)

            def diff(k):
                return a[k][ai, sl, sl] - b[k][bi, sl, sl]

            s = abs(diff("speed"))
            v = np.hypot(diff("u"), diff("v"))
            rows.append(
                dict(
                    day=day,
                    width=width,
                    instants=len(t),
                    cells=(2 * n) ** 2,
                    speed_mae=s.mean(),
                    speed_p95=np.quantile(s, 0.95),
                    vector_mean=v.mean(),
                    vector_p95=np.quantile(v, 0.95),
                )
            )
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    p.add_argument("specs", nargs="+")
    a = p.parse_args()
    data = {}
    for spec in a.specs:
        key, path = spec.split("=", 1)
        assert key not in data
        with np.load(path) as d:
            data[key] = average(d)
    rows = [
        dict(first=i, second=j, **row)
        for i, j in combinations(data, 2)
        for row in compare(data[i], data[j])
    ]
    assert rows
    pd.DataFrame(rows).to_csv(a.output, index=False, float_format="%.7f")
