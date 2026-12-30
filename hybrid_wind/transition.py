"""Compare conditioning networks on the same weather at the start of 2010."""

from pathlib import Path
import json
import sys

import numpy as np

from .replay import save


def extract():
    from analysis.wind2020.extract import B, M, Y, chunk

    config = (M.parent / "production-models/wmeanh_model/artifacts/model_config.yaml").read_text()
    names = [
        line.strip()[2:] for line in config.split("  all:\n")[1].split("\nmodel:")[0].splitlines()
    ]
    s = B / "stations"
    ids, ctx = chunk(Y, "station"), chunk(s / "y_test_context.zarr", "station")
    x, y = s / "x.zarr", s / "y.zarr"
    pool = chunk(x, "station")
    np.testing.assert_array_equal(pool, chunk(y, "station"))
    cols = [list(pool).index(k) for k in np.r_[ctx, ids]]
    if len(ctx) != 685 or len(ids) != 83 or len(set(cols)) != len(cols):
        raise ValueError("wrong split")
    t = np.arange(168) - 87648
    for path in x, y:
        np.testing.assert_array_equal(chunk(path, "time")[: len(t)], t)
    f = {}
    for k in names:
        dims = json.loads((x / k / "zarr.json").read_text())["dimension_names"]
        if dims == ["time", "station"]:
            a = chunk(x, k)[: len(t), cols]
        elif dims == ["station"]:
            a = chunk(x, k)[None, cols]
        elif dims == ["time"]:
            a = chunk(x, k)[: len(t), None]
        else:
            raise ValueError(k)
        if not np.isfinite(a).all():
            print("incomplete", k, (~np.isfinite(a)).sum(), flush=True)
        f[k] = a
    obs = chunk(y, "WmeanH")[cols[: len(ctx)], : len(t)].T
    print("first and last", t[[0, -1]], "stations", np.isfinite(obs).sum(1)[[0, -1]], flush=True)
    save(Path("week.npz"), ids=ids, context=ctx, t=t, y=obs, **f)


def run(source, week, mask, n):
    from analysis.wind2020.predict import predict

    a = np.load(week)
    inv = np.load(source / "hybrid/splits-6033272/availability.npz")
    m = np.load(mask)
    target = np.load(source / "sek2020/annual-target.npz")
    swiss = (target["smn"] | target["spn"]).astype(bool)
    np.testing.assert_array_equal(a["ids"], target["ids"])
    np.testing.assert_array_equal(np.r_[a["context"], a["ids"][swiss]], inv["ids"])
    np.testing.assert_array_equal(a["t"], inv["times"][:168])
    np.testing.assert_array_equal(np.isfinite(a["y"]), inv["finite"][:168, :685])
    if n not in (1, 168) or set(a["context"]) & set(a["ids"]):
        raise ValueError("wrong comparison")
    restricted = np.isin(a["context"], m["context"][m["transition"]])
    if restricted.sum() != 76 or not np.isfinite(a["y"][0, restricted]).all():
        raise ValueError("wrong early network")
    x = {k: a[k][:n] for k in a.files if k.startswith(("NWP_", "TIME_", "TOPO_", "WRI_"))}
    for key, v in x.items():
        if not np.isfinite(v).all():
            raise ValueError(("missing predictor", key))
    pred = []
    for name, keep in [("common", restricted), ("archive", np.ones(685, dtype=bool))]:
        obs = a["y"][:n].copy()
        obs[:, ~keep] = np.nan
        print(name, "mean reporting", np.isfinite(obs).sum(1).mean())
        save(
            Path(name + "-context.npz"),
            ids=a["ids"],
            context=a["context"],
            t=a["t"][:n],
            y=obs,
            **x,
        )
        predict(name, source / "sek2020/prod")
        pred.append(np.load(name + "-prod.npz")["pred"][:, swiss])
    delta = pred[1] - pred[0]
    print(
        n,
        "archive minus common mean, MAE, abs P95, max",
        delta.mean(),
        abs(delta).mean(),
        np.percentile(abs(delta), 95),
        abs(delta).max(),
    )
    print("range of site mean changes", delta.mean(0).min(), delta.mean(0).max())


if __name__ == "__main__":
    if sys.argv[1] == "extract":
        extract()
    else:
        run(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]))
