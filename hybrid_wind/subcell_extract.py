"""Extract bounded patches of archived 50 m terrain around the 48 withheld grid cells."""

import ctypes as ct
import json
import os
from pathlib import Path
import sys

import numpy as np

from .daily import sealed
from .operational import locate
from .produce import digest
from .replay import save

SITES = "b0c286eefbbcf44ee59f88d9ab367f30f2f86233fdcb0bc3216809174eafcb12"
GRID = "97ba3b2e9cb22a2cf6b2e18f4c00dd5ae34c312686adfe4cbb01d8102d137f07"
KEYS = (
    "dem",
    "TPI_500M",
    "TPI_2000M",
    "WE_DERIVATIVE_2000M_SIGRATIO1",
    "SN_DERIVATIVE_2000M_SIGRATIO1",
)
OFFSETS = np.arange(-5, 6) * 50


def axis(src, key):
    meta = json.loads((src / key / "zarr.json").read_text())
    if (
        meta["data_type"] != "float64"
        or meta["codecs"][-1]["name"] != "zstd"
        or meta["chunk_grid"]["configuration"]["chunk_shape"] != meta["shape"]
        or meta["dimension_names"] != [key]
        or not 10000 < meta["shape"][0] < 20000
    ):
        raise ValueError("unexpected terrain axis")
    data = (src / key / "c/0").read_bytes()
    size = meta["shape"][0] * 8
    lib = ct.CDLL(str(Path(os.environ["BLOSC"]).parent / "libzstd.so"))
    lib.ZSTD_decompress.restype = ct.c_size_t
    buf = ct.create_string_buffer(size)
    if lib.ZSTD_decompress(buf, ct.c_size_t(size), data, ct.c_size_t(len(data))) != size:
        raise ValueError("cannot read terrain axis")
    return np.frombuffer(buf.raw, dtype="<f8")


def indices(a, coords):
    if a.ndim != 1 or len(a) < 2 or abs(a[1] - a[0]) != 50 or not np.all(np.diff(a) == a[1] - a[0]):
        raise ValueError("expected regular 50 m terrain")
    ix = np.rint((coords - a[0]) / (a[1] - a[0])).astype(int)
    if ix.min() < 0 or ix.max() >= len(a) or not np.array_equal(a[ix], coords):
        raise ValueError("terrain does not cover requested coordinates exactly")
    return ix


def extract(src, key, y, x, j, i):
    from analysis.wind2020.extract import chunk

    meta = json.loads((src / key / "zarr.json").read_text())
    if (
        meta["dimension_names"] != ["y", "x"]
        or meta["shape"] != [len(y), len(x)]
        or meta["chunk_grid"]["configuration"]["chunk_shape"] != [4096, 4096]
        or meta["data_type"] != "float32"
    ):
        raise ValueError("unrecognized field layout")
    out = np.full(j.shape, np.nan, "f4")
    for row, col in np.unique(np.column_stack([j.ravel() // 4096, i.ravel() // 4096]), axis=0):
        use = (j // 4096 == row) & (i // 4096 == col)
        block = chunk(src, key, row, col)
        out[use] = block[j[use] % 4096, i[use] % 4096]
        del block
    if not np.isfinite(out).all():
        raise ValueError("missing fine terrain")
    return out


def run(root):
    points = sealed(root / "hybrid/season-6036521", "2019-02-05")
    grid = root / "hybrid/withhold-6033154/grid.npz"
    if digest(points) != SITES or digest(grid) != GRID:
        raise ValueError("unrecognized sites or grid")
    src = Path(os.environ["SEK_INPUT"]) / "raw/topo/topo.zarr"
    x, y = (axis(src, k) for k in ("x", "y"))
    with np.load(points) as s, np.load(grid) as g:
        data = {k: s[k] for k in ("ids", "e", "n")}
        if len(set(s["ids"])) != 48:
            raise ValueError("wrong site selection")
        for key, k in [("x", "e"), ("y", "n")]:
            ix, edge = locate(g[key], s[k])
            if (edge <= 0).any():
                raise ValueError("outside national grid")
            data[key] = g[key][ix, None] + OFFSETS
        j, i = np.broadcast_arrays(
            indices(y, data["y"])[:, :, None], indices(x, data["x"])[:, None, :]
        )
        for k in KEYS:
            out = extract(src, k, y, x, j, i)
            ref = g["TOPO_" + k.upper()][locate(g["y"], s["n"])[0], locate(g["x"], s["e"])[0]]
            print(k, "maximum centre difference", abs(out[:, 5, 5] - ref).max(), flush=True)
            data[k] = out
    save(
        Path("patch.npz"),
        **data,
        grid=GRID,
        points=SITES,
        revision=os.environ["COORDINATOR_COMMIT"],
        hicar=os.environ["HICAR_COMMIT"],
        manifest=os.environ["DRIVER_SHA"],
    )
    print("patch", digest(Path("patch.npz")))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
