"""Does two-sided terrain openness distinguish passes from sheltered basins?"""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.ndimage import map_coordinates

from .annual import paired_changes
from .conditional import HOUR, blocks
from .corridor_exposure import controls, descriptors, sample
from .corridor_exposure_score import calendar
from .corridor_score import setup, transfer
from .dense_score import speed_metrics
from .replay import save


def opposite(rise):
    """For the best opposing pair return higher side, asymmetry and lateral relief."""
    if rise.ndim != 2 or rise.shape[0] != 32 or not np.isfinite(rise).all():
        raise ValueError("expected 32 finite azimuth profiles")
    high = np.maximum(rise[:16], rise[16:])
    low = np.minimum(rise[:16], rise[16:])
    i = np.argmin(high, axis=0)
    j = np.arange(len(i))
    pair = (high + low) / 2
    return np.column_stack([high[i, j], high[i, j] - low[i, j], pair[(i + 8) % 16, j] - pair[i, j]])


def relief(dem, x, y):
    if x.ndim != 1 or x.shape != y.shape or dem.ndim != 2:
        raise ValueError("expected paired terrain coordinates")
    angle = np.arange(32)[:, None, None] * np.pi / 16
    distance = np.arange(2, 33)[None, :, None]

    def interp(a, b):
        return map_coordinates(dem, [b, a], order=1, mode="constant", cval=np.nan)

    origin = interp(x, y)
    delta = interp(x + distance * np.cos(angle), y + distance * np.sin(angle)) - origin
    return np.column_stack([opposite(d.mean(1)) for d in (delta[:, :7], delta[:, 7:])]).astype("f4")


def terrain(h, ids, x, geo):
    # descriptors verifies the plan, extra split, weather, DEM and station ordering.
    learn, meta = descriptors(h, ids, x, geo)
    with (
        np.load(h / "quality-747e56d/plan-2020.npz") as p,
        np.load(h / "extra-689e7db/extra.npz") as b,
        np.load(h.parent / "sek2020/annual-context.npz") as a,
        np.load(h.parent / "sek2020/grid.npz") as g,
    ):
        order = np.r_[p["context"], b["ids"], ids]
        loc = pd.Index(np.r_[a["context"], a["ids"]]).get_indexer(order)
        if loc.min() < 0 or len(order) != x.shape[1] + len(ids):
            raise ValueError("unknown terrain position")
        np.testing.assert_array_equal(a["TOPO_TPI_2000M"][0, loc], np.r_[learn["tpi"], meta["tpi"]])
        xx = (a["TOPO_EASTING"][0, loc] - g["e"][0]) / 250
        yy = (a["TOPO_NORTHING"][0, loc] - g["n"][0]) / 250
        static = relief(g["dem"].astype(float), xx, yy)
        offset = a["TOPO_model_elevation_difference"][0, loc, None].astype("f4")
        if not np.isfinite(offset).all():
            raise ValueError("missing model elevation difference")
    arms = dict(original=static[:, :0], opposite=static, offset=offset)
    return (
        meta,
        {k: v[: -len(ids)] for k, v in arms.items()},
        {k: v[-len(ids) :] for k, v in arms.items()},
    )


def fit(x, y, train, arms):
    from sklearn.ensemble import HistGradientBoostingRegressor

    z, obs, j = sample(x, y, train)
    print("sample and events", len(j), (obs > 8).sum(), flush=True)
    return {
        k: HistGradientBoostingRegressor(
            max_leaf_nodes=7,
            max_iter=48,
            learning_rate=0.1,
            min_samples_leaf=500,
            early_stopping=False,
            random_state=2020,
        ).fit(np.column_stack([z, v[j]]), obs - z[:, 0])
        for k, v in arms.items()
    }


def predict(z, models, arms):
    if not np.isfinite(z).all():
        raise ValueError("missing prediction input")
    flat = z.reshape(-1, z.shape[-1])
    return {
        k: np.maximum(
            0, flat[:, 0] + model.predict(np.column_stack([flat, np.tile(arms[k], (len(z), 1))]))
        ).reshape(z.shape[:2])
        for k, model in models.items()
    }


def score(year, ids, when, meta, obs, out, pilot, *, stem="pass"):
    tpi = meta["tpi"]
    groups = dict(
        all=np.ones_like(tpi, bool),
        valley=tpi < -50,
        high=tpi > 50,
        ground=(meta["sensor"] == [10, 0]).all(1),
    )
    rows = []
    changes = []
    if not pilot:
        _, full = calendar(year, when, obs)
    for method, v in out.items():
        for name, mask in [*groups.items(), *((site, ids == site) for site in ids)]:
            if np.isfinite(obs[:, mask]).any(0).all():
                rows.append(
                    dict(method=method, group=name, **speed_metrics(obs[:, mask], v[:, mask]))
                )
        if not pilot and method != "original":
            changes.append(
                paired_changes(
                    full(obs), full(v), full(out["original"]), meta["e"], meta["n"], seed=year
                ).assign(method=method)
            )
    frame = pd.DataFrame(rows)
    print(
        frame[frame.group.isin(["all", "valley", "VSMAD", "SLFFLU", "SLFKE2"])]
        .round(4)
        .to_string(index=False)
    )
    frame.to_csv(f"scores-{year}.csv", index=False)
    if changes:
        pd.concat(changes).to_csv(f"paired-{year}.csv", index=False)
    save(Path(f"{stem}-{year}.npz"), ids=ids, ending=when, obs=obs, **out)


def run(h, mode):
    import sklearn

    print(sklearn.__version__, mode, flush=True)
    gp, ids, when, x, y, z, geo = setup(h)
    meta, learn, test = terrain(h, ids, x, geo)
    save(Path("terrain.npz"), ids=ids, **test)
    if mode in ("pilot", "development"):
        mean, obs, ref = controls(h, 2020, ids, when, meta, False)
        np.testing.assert_array_equal(z[..., 0], mean.astype("f4"))
        out = {k: np.full(obs.shape, np.nan) for k in learn}
        for q, (train, hold) in enumerate(blocks(when)):
            pred = predict(z[hold], fit(x, y, train, learn), test)
            np.testing.assert_array_equal(ref[hold, :, 0], pred["original"])
            if mode == "pilot":
                score(2020, ids, when[hold], meta, obs[hold], pred, True)
                return
            if q == 0:
                with np.load("../pilot/pass-2020.npz") as p:
                    for k, v in dict(ending=when[hold], ids=ids, obs=obs[hold], **pred).items():
                        np.testing.assert_array_equal(p[k], v)
            for k in pred:
                out[k][hold] = pred[k]
        if any(not np.isfinite(v).all() for v in out.values()):
            raise ValueError("incomplete development coverage")
        score(2020, ids, when, meta, obs, out, False)
    elif mode == "transfer":
        train = (when - HOUR >= np.datetime64("2020-01-08")) & (
            when - HOUR < np.datetime64("2020-12-31T22")
        )
        if train.sum() != 8590:
            raise ValueError("unexpected transfer dates")
        models = fit(x, y, train, learn)
        for year in (2019, 2023):
            times, z, _ = transfer(h, year, ids, geo, gp)
            mean, obs, ref = controls(h, year, ids, times, meta, False)
            np.testing.assert_array_equal(z[..., 0], mean.astype("f4"))
            out = predict(z, models, test)
            np.testing.assert_array_equal(ref[..., 0], out["original"])
            score(year, ids, times, meta, obs, out, False)
    else:
        raise ValueError("expected pilot, development or transfer")


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
