"""Direction-matched hourly 10 m scalar profiles on native and LV95 supports."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer

from gates import BINS
from verify import metrics


def hourly(d):
    t = d["time"]
    assert (np.diff(t) == 300).all()
    speed = np.hypot(d["u10"], d["v10"])
    return {
        int(t[i] // 3600): (0.5 * (speed[i - 12] + speed[i]) + speed[i - 11 : i].sum(axis=0)) / 12
        for i in range(12, len(t))
        if t[i] % 3600 == 0 and 0 <= t[i] < 48 * 3600
    }


def indexer(origin_x, origin_y, dx, size, transform=None):
    def index(e, n):
        x, y = transform(e, n) if transform is not None else (e, n)
        i = np.floor((x - origin_x) / dx).astype(int)
        j = np.floor((y - origin_y) / dx).astype(int)
        if min(i.min(), j.min()) < 0 or max(i.max(), j.max()) >= size:
            raise ValueError("Transect exceeds grid")
        return j * size + i

    return index


def weights(index, e, n, count):
    # Midpoints integrate constant native cells over the actual LV95 footprint.
    # Repeat at twice the sampling rate to bound numerical sensitivity.
    a = (np.arange(count) + 0.5) * 250 / count
    x, y = np.meshgrid(e + a, n + a)
    ids, freq = np.unique(index(x, y), return_counts=True)
    return ids, freq / count**2


def sampler(index, support):
    s = np.arange(-750, 750) + 0.5
    x = 2779824 - s * np.sqrt(0.75)
    y = 1192219 + s * 0.5
    if support == "native":
        ids = index(x, y)
        return lambda a: a.ravel()[ids]
    cells, inv = np.unique(np.column_stack([x // 250, y // 250]), axis=0, return_inverse=True)
    samples = [weights(index, i * 250, j * 250, support) for i, j in cells]
    return lambda a: np.array([a.ravel()[k] @ w for k, w in samples])[inv.ravel()]


def profiles(d, m, events, label):
    fields = hourly(d)
    dx = int(d["dx"])
    axis = d["axis8"]
    tr = Transformer.from_crs(2056, str(d["crs"]), always_xy=True)
    hi = indexer(axis[0] - dx / 2, axis[0] - dx / 2, dx, len(axis), tr.transform)
    size = 4000 // dx
    ml = indexer(2778000, 1190000, dx, size)
    assert np.array_equal(ml(m["x"][: size**2], m["y"][: size**2]), np.arange(size**2))
    assert np.array_equal(m["t"], 20448 + np.arange(48))
    rows = []
    for model in ["HICAR", "MLWind withheld", "MLWind full"]:
        idx = hi if model == "HICAR" else ml
        native, common, check = [sampler(idx, k) for k in ("native", 200, 100)]
        for sign, group in events.groupby("sign"):
            for shift in [0, -1]:
                hours = np.unique(group.hour) + shift
                if not set(hours).issubset(fields):
                    continue
                if model == "HICAR":
                    field = np.mean([fields[h] for h in hours], axis=0)
                else:
                    field = m[model.split()[1]][hours, : size**2].mean(axis=0)
                for support, sample in [("native", native), ("LV95_250m", common)]:
                    line = sample(field)[:: int(sign)]
                    p = line[435:1065].reshape(7, 90).mean(axis=1)
                    delta = (
                        np.nan
                        if support == "native"
                        else np.max(abs(check(field)[:: int(sign)] - line))
                    )
                    row = metrics(p)
                    # Positive speed alone cannot identify a reversal.
                    row.pop("reversal")
                    rows.append(
                        dict(
                            run=label,
                            model=model,
                            dx=dx,
                            extent=int(d["extent"]),
                            support=support,
                            shift=shift,
                            flow="SE" if sign < 0 else "NW",
                            hours=len(hours),
                            scans=len(group),
                            quadrature_max=delta,
                            **row,
                            **{str(k): v for k, v in zip(BINS, p)},
                        )
                    )
    return pd.DataFrame(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ["core", "ml", "events", "out"]:
        parser.add_argument(arg, type=Path)
    parser.add_argument("label")
    a = parser.parse_args()
    with np.load(a.core) as core, np.load(a.ml) as m:
        data = profiles(
            {k: core[k] for k in ("time", "axis8", "u10", "v10", "dx", "extent", "crs")},
            m,
            pd.read_csv(a.events),
            a.label,
        )
    assert not data.empty
    data.to_csv(a.out, index=False, float_format="%.7f")
