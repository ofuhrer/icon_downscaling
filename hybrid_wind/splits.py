"""Audit timestamps and observation availability without scoring reserved years."""

from datetime import datetime, timedelta
import json
from pathlib import Path

import numpy as np

from .replay import save


def axis(folder, read):
    meta = json.loads((folder / "time/zarr.json").read_text())
    (n,) = meta["shape"]
    (width,) = meta["chunk_grid"]["configuration"]["chunk_shape"]
    t = np.concatenate([read(folder, "time", k) for k in range((n + width - 1) // width)])[:n]
    if len(np.unique(t)) != n:
        raise ValueError(f"duplicate time in {folder.name}")
    return t


def inventory():
    from analysis.wind2020.extract import B, Y, G, chunk

    start = datetime(2020, 1, 1)

    def offset(year):
        return (datetime(year, 1, 1) - start) // timedelta(hours=1)

    def stamp(h):
        return (start + timedelta(hours=int(h))).isoformat()

    s = B / "stations"
    test = chunk(Y, "station")
    swiss = (chunk(Y, "smn") | chunk(Y, "spn")).astype(bool)
    context = chunk(s / "y_test_context.zarr", "station")
    if len(context) != 685 or len(test) != 83 or swiss.sum() != 48 or set(test) & set(context):
        raise ValueError("unexpected partition")
    axes = {}
    for name in ("train", "val_context", "val_target", "test_context", "test_target"):
        x, y = [s / f"{p}_{name}.zarr" for p in "xy"]
        tx, ty = [axis(folder, chunk) for folder in (x, y)]
        np.testing.assert_array_equal(tx, ty)
        ids = chunk(x, "station")
        np.testing.assert_array_equal(ids, chunk(y, "station"))
        axes[name] = tx
        overlap = set(ids) & set(test)
        years, counts = np.unique(
            [(start + timedelta(hours=int(i))).year for i in tx], return_counts=True
        )
        print(
            name,
            len(ids),
            "overlap",
            len(overlap),
            len(overlap & set(test[swiss])),
            "end years",
            list(zip(years.tolist(), counts.tolist())),
            flush=True,
        )
        if name == "train" and overlap:
            print("training ID overlap", sorted(overlap))
    t = axis(s / "x.zarr", chunk)
    np.testing.assert_array_equal(t, axis(s / "y.zarr", chunk))
    tg = axis(G, chunk)
    for label, times in [("station", t), ("grid", tg)]:
        expected = np.arange(offset(2005) + 1, offset(2025) + 1)
        missing = np.setdiff1d(expected, times)
        print(
            label,
            len(times),
            stamp(times.min()),
            stamp(times.max()),
            "missing requested hours",
            len(missing),
            "first/last",
            stamp(missing.min()) if len(missing) else "-",
            stamp(missing.max()) if len(missing) else "-",
            "internal gaps",
            int(times.max() - times.min() + 1 - len(times)),
            flush=True,
        )
    stations = chunk(s / "y.zarr", "station")
    np.testing.assert_array_equal(stations, chunk(s / "x.zarr", "station"))
    ids = np.r_[context, test[swiss]]
    cols = np.array([list(stations).index(name) for name in ids])
    keep = (t > offset(2005)) & (t <= offset(2025))
    meta = json.loads((s / "y.zarr/WmeanH/zarr.json").read_text())
    n, width = meta["chunk_grid"]["configuration"]["chunk_shape"]
    if n != len(stations) or meta["shape"] != [n, len(t)]:
        raise ValueError("shape")
    avail = np.zeros((len(t), len(ids)), bool)
    for k in range((len(t) + width - 1) // width):
        rows = slice(k * width, min(len(t), (k + 1) * width))
        a = chunk(s / "y.zarr", "WmeanH", 0, k)
        avail[rows] = np.isfinite(a[cols, : rows.stop - rows.start]).T
    for year in (2019, 2020, 2023):
        want = np.arange(offset(year) + 1, offset(year + 1) + 1)
        mask = np.isin(t, want)
        nobs = avail[mask, : len(context)].sum(1)
        sites = avail[mask, len(context) :].sum(0)
        print(
            year,
            len(want),
            "station",
            int(mask.sum()),
            "grid",
            int(np.isin(tg, want).sum()),
            "training/validation overlap",
            [int(np.isin(axes[k], want).sum()) for k in ("train", "val_context", "val_target")],
            "context min/mean",
            nobs.min(),
            round(nobs.mean(), 2),
            "target count",
            sites.sum(),
            "sites >=90%",
            int((sites >= 0.9 * len(want)).sum()),
            flush=True,
        )
    save(Path("availability.npz"), times=t[keep], grid_time=tg, ids=ids, finite=avail[keep], **axes)


if __name__ == "__main__":
    inventory()
