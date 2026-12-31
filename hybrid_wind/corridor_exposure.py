"""Separate terrain, network weighting and sensor-height effects on held-out point winds."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .additional_score import EXTRA
from .conditional import blocks, HOUR
from .corridor_buffer import buffered
from .corridor_events import PREDICTIONS
from .corridor_score import CASES, geometry, setup, transfer
from .daily import sealed
from .network_spread import PLAN
from .point_year import PLANS
from .produce import digest
from .replay import save
from .valley_exposure import ARCHIVE

EVENTS = {
    2020: "b92aebd5e7f0817e359b3e022c63463adee3cb22f04bc63270cacaa744d446ea",
    2019: "5a808577fd49abbf1480c3d22d491e27fa648681bfda8918969f833602eb4f76",
    2023: "17586116a664f63e0dc99c0fe6fc23a8ab3aca6c3d345f449849fe1c527188c1",
}
REMOTE = {
    2019: (
        "7b6d801b109431ed7c75ee61dcd7460f67656f6c76e28efb968e10033c910338",
        "55e358588aaf5da6b4ffe15e48ab643eb10ae2dba0ceb79ef4f5ea17db6a775e",
    ),
    2023: (
        "56d8d55d997b564fa5a7eb3df49aadfc3f2f77b701bb86c895d80d6e2e230084",
        "df460f6bc9b8ed2713851ae602b098f8b8a3f4797dcb48c12688f5e1b1d95da9",
    ),
}
ARMS = ("original", "site", "network", "skyline", "sensor", "ten_m")


def band(tpi):
    return np.where(tpi > 50, 1, np.where(tpi < -50, -1, 0))


def weights(j, tpi, smn):
    """Equal total per sampled site or equal total per network within each terrain band."""
    if (
        j.ndim != 1
        or not j.size
        or j.min() < 0
        or j.max() >= len(tpi)
        or smn.shape != tpi.shape
        or smn.dtype != bool
        or not np.isfinite(tpi).all()
    ):
        raise ValueError("invalid network")
    count = np.bincount(j, minlength=len(tpi))
    site = len(j) / np.count_nonzero(count) / count[j]
    net = np.ones(len(j))
    group = band(tpi)[j]
    for g in np.unique(group):
        active = group == g
        for label in (False, True):
            ix = active & (smn[j] == label)
            if not ix.any():
                raise ValueError("terrain group lacks a network")
            net[ix] = active.sum() / (2 * ix.sum())
    return dict(site=site, network=net)


def skyline(rays):
    """Absolute exposure supplements the existing flow-relative angle contrasts."""
    if rays.ndim != 2 or rays.shape[0] != 32 or not np.isfinite(rays).all():
        raise ValueError("invalid terrain rays")
    return np.stack([rays.mean(0), rays.min(0), rays.max(0), (rays < 0).mean(0)], axis=1).astype(
        "f4"
    )


def descriptors(h, ids, x, geo):
    meta = h / "stations_metadata.csv"
    plan = h / "quality-747e56d/plan-2020.npz"
    extra = h / "extra-689e7db/extra.npz"
    context = h.parent / "sek2020/annual-context.npz"
    grid = h.parent / "sek2020/grid.npz"
    if list(map(digest, (plan, extra, context, grid))) != [
        PLAN,
        EXTRA,
        ARCHIVE["annual-context"],
        ARCHIVE["grid"],
    ]:
        raise ValueError("changed terrain or station split")
    with np.load(plan) as p, np.load(extra) as b, np.load(context) as a, np.load(grid) as g:
        if digest(meta) != p["inputs"][-2]:
            raise ValueError("changed station metadata")
        train = np.r_[p["context"], b["ids"]]
        all_ids = np.r_[train, ids]
        if (
            len(set(all_ids)) != len(all_ids)
            or len(train) != x.shape[1]
            or set(train) & set(a["ids"])
        ):
            raise ValueError("overlapping calibration and verification")
        np.testing.assert_array_equal(ids, p["ids"])
        cols = pd.Index(np.r_[a["context"], a["ids"]]).get_indexer(all_ids)
        if cols.min() < 0:
            raise ValueError("unmapped site")
        tpi, small, dem, rays = geometry(g, a, cols)
        for i, v in enumerate([tpi, small, dem]):
            np.testing.assert_array_equal(v[: len(train)], x[0, :, i + 2])
        np.testing.assert_array_equal(rays[:, len(train) :], geo[-1])
        m = pd.read_csv(meta).set_index("station", verify_integrity=True).loc[all_ids]
        mast = m[["height_above_ground", "height_on_roof"]].to_numpy(dtype="f4")
        if (
            not np.isfinite(mast).all()
            or (mast[:, 0] <= 0).any()
            or (mast[:, 1] < 0).any()
            or not (m.smn ^ m.spn).all()
        ):
            raise ValueError("invalid mast data")
        np.testing.assert_array_equal(p["smn"], m.smn.to_numpy()[len(train) :])
        np.testing.assert_array_equal(p["ground"], (mast[len(train) :] == [10, 0]).all(1))
        keep = np.isin(g["sites"], ids)
        np.testing.assert_array_equal(g["sites"][keep], ids)
        pos = dict(e=g["sx"][keep], n=g["sy"][keep])
    columns = dict(smn=m.smn.to_numpy(), tpi=tpi, skyline=skyline(rays), sensor=mast)
    return (
        {k: v[: len(train)] for k, v in columns.items()},
        {k: v[len(train) :] for k, v in columns.items()} | pos,
    )


def sample(x, y, train):
    if x.shape != (*y.shape, 11) or train.dtype != bool or train.shape != (len(y),):
        raise ValueError("misaligned sample")
    valid = np.isfinite(x[..., 0]) & train[:, None]
    if not np.isfinite(y[valid]).all() or not valid.any():
        raise ValueError("missing labels")
    rows = np.flatnonzero(valid)
    ix = np.random.default_rng(2020).choice(rows, min(len(rows), 400000), replace=False)
    i, j = np.unravel_index(ix, y.shape)
    if not np.isfinite(x[i, j]).all():
        raise ValueError("invalid training predictors")
    return x[i, j], y[i, j].astype(float), j


def fit(x, y, train, meta, label):
    from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor

    z, obs, j = sample(x, y, train)
    w = weights(j, meta["tpi"], meta["smn"])
    tb = band(meta["tpi"])[j]
    rows = []
    for g in (-1, 0, 1):
        for network in (True, False):
            use = (tb == g) & (meta["smn"][j] == network)
            rows.append(
                dict(
                    fold=label,
                    terrain=g,
                    smn=network,
                    sites=len(np.unique(j[use])),
                    reports=use.sum(),
                    events=(obs[use] > 8).sum(),
                    mean=obs[use].mean(),
                    weighted=w["network"][use].sum(),
                    max_site_weight=w["site"][use].max(),
                )
            )
    print(label, "sample and events", len(j), (obs > 8).sum(), flush=True)
    args = dict(
        max_leaf_nodes=7,
        max_iter=48,
        learning_rate=0.1,
        min_samples_leaf=500,
        early_stopping=False,
        random_state=2020,
    )
    models = {}
    for name in ARMS[:-1]:
        inputs = np.column_stack([z, meta[name][j]]) if name in ("sensor", "skyline") else z
        models[name] = (
            HistGradientBoostingRegressor(**args).fit(
                inputs, obs - z[:, 0], sample_weight=w.get(name)
            ),
            HistGradientBoostingClassifier(**args).fit(inputs, obs > 8, sample_weight=w.get(name)),
        )
    return models, rows


def predict(models, z, meta):
    if not np.isfinite(z).all():
        raise ValueError("missing test inputs")
    out = {}
    flat = z.reshape(-1, z.shape[-1])
    for name in ARMS:
        key = "sensor" if name == "ten_m" else name
        speed, events = models[key]
        mat = flat
        if key in ("sensor", "skyline"):
            field = (
                meta[key]
                if name != "ten_m"
                else np.broadcast_to(np.array([10, 0], dtype="f4"), meta[key].shape)
            )
            mat = np.column_stack([flat, np.tile(field, (len(z), 1))])
        out[name] = np.stack(
            [np.maximum(0, flat[:, 0] + speed.predict(mat)), events.predict_proba(mat)[:, 1]],
            axis=-1,
        ).reshape(*z.shape[:2], 2)
    return out


def controls(h, year, ids, times, meta, buffer):
    if buffer:
        pa = h / f"corridor-buffer-ef42fb5/buffer-{year}.npz"
        pb = h / f"event-buffer-af5528f/events-{year}.npz"
        sha = REMOTE[year]
    else:
        mode = "development" if year == 2020 else "transfer"
        pa = h / f"corridor-{mode}-8893511/predictions-{year}.npz"
        pb = h / f"event-{mode}-c31ebb2/events-{year}.npz"
        sha = (PREDICTIONS[year], EVENTS[year])
    plan = h / (
        "quality-747e56d/plan-2020.npz"
        if year == 2020
        else f"quality-reserved-747e56d/plan-{year}.npz"
    )
    if (digest(pa), digest(pb)) != sha or digest(plan) != PLANS.get(year, PLAN):
        raise ValueError("incorrect annual control")
    with np.load(pa) as a, np.load(pb) as b, np.load(plan) as p:
        for f in [a, b]:
            np.testing.assert_array_equal(f["ids"], ids)
            np.testing.assert_array_equal(f["ending"], times)
        np.testing.assert_array_equal(a["obs"], b["obs"])
        np.testing.assert_array_equal(meta["tpi"], b["tpi"])
        np.testing.assert_array_equal(ids, p["ids"])
        np.testing.assert_array_equal(meta["smn"], p["smn"])
        np.testing.assert_array_equal((meta["sensor"] == [10, 0]).all(1), p["ground"])
        rows = np.searchsorted(p["ending_utc"], times)
        np.testing.assert_array_equal(p["ending_utc"][rows], times)
        np.testing.assert_array_equal(p["good"][rows], np.isfinite(a["obs"]))
        return a["gp"], a["obs"], np.stack([a["directional"], b["directional"]], -1)


def check(out, ref, mast):
    np.testing.assert_array_equal(out["original"], ref)
    ground = (mast == [10, 0]).all(1)
    np.testing.assert_array_equal(out["sensor"][:, ground], out["ten_m"][:, ground])
    for k in ARMS:
        v = out[k]
        if (
            v.shape != ref.shape
            or not np.isfinite(v).all()
            or (v < 0).any()
            or (v[..., 1] > 1).any()
        ):
            raise ValueError("invalid forecast")


def run(h, mode):
    import sklearn

    print("sklearn", sklearn.__version__, mode, flush=True)
    gp, ids, when, x, y, test, geo = setup(h)
    learn, meta = descriptors(h, ids, x, geo)
    summary = []
    attributes = dict(
        ids=ids, mast=meta["sensor"], **{k: meta[k] for k in ("tpi", "smn", "e", "n")}
    )
    if mode in ("development", "pilot"):
        mean, obs, ref = controls(h, 2020, ids, when, meta, False)
        np.testing.assert_array_equal(test[..., 0], mean.astype("f4"))
        output = {k: np.full_like(ref, np.nan) for k in ARMS}
        for q, (train, hold) in enumerate(blocks(when), 1):
            models, rows = fit(x, y, train, learn, f"Q{q}")
            summary.extend(rows)
            pred = predict(models, test[hold], meta)
            check(pred, ref[hold], meta["sensor"])
            if mode == "pilot":
                save(Path("pilot.npz"), ending=when[hold], obs=obs[hold], **attributes, **pred)
                break
            for k, v in pred.items():
                output[k][hold] = v
        else:
            check(output, ref, meta["sensor"])
            save(Path("exposure-2020.npz"), ending=when, obs=obs, **attributes, **output)
    elif mode in ("transfer", "buffer"):
        train = (when - HOUR >= np.datetime64("2020-01-08")) & (
            when - HOUR < np.datetime64("2020-12-31T22")
        )
        if train.sum() != 8590:
            raise ValueError("unexpected training margin")
        if mode == "buffer":
            keep = buffered(h, gp, ids, when, x, y, train)
        models, summary = fit(x, y, train, learn, "transfer")
        for year in (2019, 2023):
            times, z, _ = transfer(h, year, ids, geo, gp)
            mean, obs, ref = controls(h, year, ids, times, meta, mode == "buffer")
            if mode == "buffer":
                with np.load(h / f"quality-reserved-747e56d/plan-{year}.npz") as p:
                    np.testing.assert_array_equal(keep, p["buffered"])
                with np.load(sealed(h / CASES[year][1], "sample")) as f:
                    np.testing.assert_array_equal(mean, f["buffered"])
                z[..., 0] = mean
            np.testing.assert_array_equal(z[..., 0], mean.astype("f4"))
            out = predict(models, z, meta)
            check(out, ref, meta["sensor"])
            save(Path(f"exposure-{year}.npz"), ending=times, obs=obs, **attributes, **out)
    else:
        raise ValueError("invalid split")
    pd.DataFrame(summary).to_csv("training.csv", mode="x", index=False)


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
