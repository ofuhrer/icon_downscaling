"""Swiss 14 Jan 2020 01 UTC input for the evaluation replay, excluding all target IDs."""

from pathlib import Path
import sys
import os
import json

import numpy as np

HOUR = 13 * 24 + 1


def extract():
    from analysis.wind2020.extract import chunk, G, M

    config = (M.parent / "production-models/wmeanh_model/artifacts/model_config.yaml").read_text()
    names = [
        line.strip()[2:] for line in config.split("  all:\n")[1].split("\nmodel:")[0].splitlines()
    ]
    t = chunk(G, "time", 2)
    row = 87648 + HOUR
    assert t[row - 2 * len(t)] == HOUR
    day, index = divmod(row, 24)
    x, y = chunk(G, "x"), chunk(G, "y")
    np.testing.assert_array_equal(x, np.arange(2474125, 2844000, 250))
    np.testing.assert_array_equal(np.sort(y), np.arange(1059125, 1324000, 250))
    data = dict(x=x, y=y, hour=HOUR)
    for key in names:
        meta = json.loads((G / key / "zarr.json").read_text())
        dims = meta["dimension_names"]
        if dims == ["time"]:
            if not key.startswith(("WRI_", "TIME_")):
                raise ValueError(key)
            continue
        if dims == ["time", "y", "x"]:
            shape = meta["chunk_grid"]["configuration"]["chunk_shape"]
            assert shape == [24, len(y), len(x)]
            v = chunk(G, key, day)[index].copy()
        else:
            assert dims == ["y", "x"]
            v = chunk(G, key).copy()
        assert v.shape == (len(y), len(x)) and np.isfinite(v).all()
        if np.array_equal(v, v[::4, ::4].repeat(4, 0).repeat(4, 1)):
            v = v[::4, ::4].copy()
        print(key, v.shape, flush=True)
        data[key] = v
    tmp = Path("grid.partial.npz")
    np.savez_compressed(tmp, **data)
    with np.load(tmp) as check:
        for name, value in data.items():
            np.testing.assert_array_equal(check[name], value)
    os.replace(tmp, "grid.npz")
    Path("grid.npz.ready").touch()


if __name__ == "__main__":
    if sys.argv[1] == "extract":
        extract()
