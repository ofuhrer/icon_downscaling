"""Swiss 2020 hourly inputs for the evaluation replay, excluding all target IDs."""

from pathlib import Path
import sys
import os
import json

import numpy as np

HOUR = 13 * 24 + 1


def extract(hour=HOUR):
    from analysis.wind2020.extract import chunk, G, M

    config = (M.parent / "production-models/wmeanh_model/artifacts/model_config.yaml").read_text()
    names = [
        line.strip()[2:] for line in config.split("  all:\n")[1].split("\nmodel:")[0].splitlines()
    ]
    t = chunk(G, "time", 2)
    if not 1 <= hour <= 8784:
        raise ValueError("2020 ending hour")
    row = 87648 + hour
    assert t[row - 2 * len(t)] == hour
    day, index = divmod(row, 24)
    x, y = chunk(G, "x"), chunk(G, "y")
    np.testing.assert_array_equal(x, np.arange(2474125, 2844000, 250))
    np.testing.assert_array_equal(np.sort(y), np.arange(1059125, 1324000, 250))
    data = dict(x=x, y=y, hour=hour)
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


def infer(source, hour=HOUR):
    import pickle
    import torch
    import yaml
    import gpytorch
    from analysis.wind2020.predict import model, ows
    from .replay import save

    torch.set_num_threads(4)
    torch.manual_seed(123)
    folder = source / "prod"
    cfg = yaml.safe_load((folder / "model_config.yaml").read_text())
    names = cfg["features"]["all"]
    with (folder / "x_transformer.pkl").open("rb") as f:
        scaler = pickle.load(f)
    c = np.load(source / "annual-context.npz")
    g = np.load("grid.npz")
    i = hour - 1
    ids = c["ids"]
    n = len(c["context"])
    assert n == 685 and len(ids) == 83 and c["t"][i] == g["hour"] == hour
    assert not set(ids) & set(c["context"])
    shape = (len(g["y"]), len(g["x"]))

    def row(k):
        a = c[k]
        return a[0 if len(a) == 1 else i]

    sites = {k: row(k) for k in names}
    X = torch.from_numpy(
        np.stack([np.broadcast_to(sites[k], (n + len(ids),)) for k in names], axis=-1).astype("f4")
    )[None]
    X = scaler.transform(X)
    params = cfg["data_transformations"]["obs_transform_params"]
    tr = ows.QuantileFittedTransformer(**params)
    y = tr.transform(torch.from_numpy(c["y"][i : i + 1]))
    gp = model(folder, X[:, :n], y, cfg, tr)
    q, weights = np.polynomial.hermite.hermgauss(40)
    a, b, d = [params[k] for k in "abc"]

    def predict(xt):
        p = gp.predict_posterior(X[:, :n], y, xt)
        mu, sd = p.mean.numpy(), p.stddev.numpy()
        return sum(
            w * a / (d + np.exp(-b * (mu + np.sqrt(2) * z * sd))) for z, w in zip(q, weights)
        ) / np.sqrt(np.pi)

    with (
        torch.no_grad(),
        gpytorch.settings.memory_efficient(True),
        gpytorch.settings.max_cholesky_size(700),
    ):
        ref = np.load(source / "annual-prod.npz")
        np.testing.assert_array_equal(ids, ref["ids"])
        assert ref["t"][i] == hour
        diff = abs(predict(X[:, n:])[0] - ref["pred"][i])
        print("station posterior replay max difference", diff.max(), flush=True)
        assert diff.max() < 0.001
        mat = np.empty((*shape, len(names)), dtype="f4")
        for j, k in enumerate(names):
            if k.startswith(("WRI_", "TIME_")):
                assert sites[k].size == 1
                mat[:, :, j] = sites[k][0]
            else:
                v = g[k]
                if v.shape != shape:
                    v = v.repeat(4, 0).repeat(4, 1)
                mat[:, :, j] = v
        out = np.empty(shape, dtype="f4")
        flat = mat.reshape(-1, len(names))
        for j in range(0, len(flat), 1024):
            sl = slice(j, j + 1024)
            out.ravel()[sl] = predict(scaler.transform(torch.from_numpy(flat[sl])[None]))[0]
            if j % 262144 == 0:
                print(j, flush=True)
    assert np.isfinite(out).all() and out.min() >= 0
    print("speed", out.min(), out.mean(), out.max())
    save(
        Path("withheld.npz"),
        speed=out,
        x=g["x"],
        y=g["y"],
        hour=hour,
        context_count=int(np.isfinite(c["y"][i]).sum()),
        excluded=ids,
        context=c["context"],
    )


if __name__ == "__main__":
    if sys.argv[1] == "extract":
        extract(int(sys.argv[2]) if len(sys.argv) > 2 else HOUR)
    elif sys.argv[1] == "infer":
        infer(Path(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else HOUR)
