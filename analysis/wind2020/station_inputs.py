"""Assemble model predictors and disjoint conditioning / evaluation station sets."""

from extract import chunk, B, Y, M, D, publish, REA
import numpy as np
import json
import os
import sys


def build(pilot=False):
    s = B / "stations"
    e = (
        B.parent
        / "3_archive/experiments/mean_custom-fixed-nn_icon_cape-cin-wri-kernel-temp-v-layers-rad-z0/results/posterior/samples.zarr"
    )
    config = (M.parent / "production-models/wmeanh_model/artifacts/model_config.yaml").read_text()
    keys = [
        line.strip()[2:] for line in config.split("  all:\n")[1].split("\nmodel:")[0].splitlines()
    ]
    xt = s / "x_test_target.zarr"
    yc = s / "y_test_context.zarr"
    x, y = s / "x.zarr", s / "y.zarr"
    ids = chunk(Y, "station")
    context = chunk(yc, "station")
    assert len(context) == 685 and len(ids) == 83 and not set(context) & set(ids)
    assert np.array_equal(ids, chunk(e, "station")) and np.array_equal(ids, chunk(xt, "station"))
    pool = chunk(x, "station").tolist()
    assert pool == chunk(y, "station").tolist()
    cols = [pool.index(i) for i in [*context, *ids]]
    t = chunk(Y, "time")
    for p in [xt, yc, e]:
        assert np.array_equal(chunk(p, "time"), t)
    ii = np.flatnonzero((t >= 1) & (t <= 8784))
    assert np.array_equal(t[ii], np.arange(1, 8761))
    start = 8760 - 24 if pilot else 0
    req = np.arange(start + 1, 8785)
    for p in [x, y]:
        t2 = chunk(p, "time", 2)
        jj = np.flatnonzero((t2 >= req[0]) & (t2 <= req[-1]))
        assert np.array_equal(t2[jj], req)
    rows = jj + 2 * len(t2) - 2 * 39119
    print("features", len(keys), rows[[0, -1]], flush=True)

    def read(key):
        meta = json.loads((x / key / "zarr.json").read_text())
        if meta["dimension_names"] == ["time", "station"]:
            assert meta["chunk_grid"]["configuration"]["chunk_shape"] == [39119, 818]
            return chunk(x, key, 2)[rows][:, cols]
        if meta["dimension_names"] == ["station"]:
            return chunk(x, key)[cols][None, :]
        assert meta["dimension_names"] == ["time"]
        return chunk(x, key)[jj + 2 * len(t2), None]

    obs = chunk(y, "WmeanH", 0, 2)[:, rows][cols].T
    assert np.allclose(obs[:-24, 685:], chunk(Y, "WmeanH")[:, ii[start:]].T, equal_nan=True)
    assert np.allclose(obs[:-24, :685], chunk(yc, "WmeanH")[:, ii[start:]].T, equal_nan=True)
    inp = {}
    for key in keys:
        a = read(key)
        assert np.isfinite(a).all(), (key, np.isnan(a).sum())
        inp[key] = a
        if key == REA:
            assert np.allclose(a[:-24, 685:], chunk(xt, REA)[ii[start:]], equal_nan=True)
        print(key, a.shape, flush=True)
    samples = np.concatenate(
        [chunk(e, "WmeanH", i) for i in range(ii[start] // 4096, ii[-1] // 4096 + 1)]
    )
    samples = samples[ii[start:] % 4096 if pilot else ii - ii[0] // 4096 * 4096]
    assert samples.shape == (len(req) - 24, 83, 101)
    label = "short" if pilot else "annual"
    publish(
        label + "-target",
        ids=ids,
        t=req,
        obs=obs[:, 685:],
        rea=inp[REA][:, 685:],
        archived=samples.mean(axis=-1),
        smn=chunk(Y, "smn"),
        spn=chunk(Y, "spn"),
    )
    # Only context observations go into the GP.
    p = D / (label + "-context.npz")
    tmp = p.with_suffix(".partial")
    with tmp.open("wb") as f:
        np.savez_compressed(f, ids=ids, t=req, context=context, y=obs[:, :685], **inp)
    with np.load(tmp) as a:
        assert a["y"].shape == (len(req), 685)
    os.replace(tmp, p)
    p.with_suffix(".ready").touch()


if __name__ == "__main__":
    build("test" in sys.argv)
