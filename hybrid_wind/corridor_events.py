"""Estimate P(hourly station speed >8 m/s) directly on the directional training split."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .annual import paired_changes
from .conditional import HOUR, blocks, correct
from .conditional_buffer import read as buffer_sample
from .corridor_buffer import BUFFER, PRIOR, buffered
from .point_year import PLANS
from .reference_scores import checked
from .corridor import predictors
from .corridor_score import CASES, setup, transfer
from .daily import sealed
from .exceedance import point_fields, probability, verify
from .produce import digest
from .replay import save
from .strong_ranking import read

PREDICTIONS = {
    2019: "5558e2ce76ebfc3e7ee057321041270449f7ff3c1766960d8e36c2b560213c5c",
    2020: "3b1e9cfe9cd695e4e82938d98ba5bbedbfe492c2050212b52bc08c9f963f929f",
    2023: "41ed2f4f0fcdf8598d258256c79c11e42c30735f56c6bc8c82acedffb3e29e8b",
}
METHODS = ("scalar", "directional")


def draw(x, y, train):
    if (
        x.shape[:2] != y.shape
        or x.shape[-1] != 11
        or train.shape != (len(y),)
        or train.dtype != bool
    ):
        raise ValueError("misaligned training split")
    valid = np.isfinite(x[..., 0]) & train[:, None]
    if not np.isfinite(y[valid]).all():
        raise ValueError("missing training labels")
    rows = np.flatnonzero(valid)
    k = np.random.default_rng(2020).choice(rows, min(len(rows), 400000), replace=False)
    z = x.reshape(-1, 11)[k]
    event = y.ravel()[k] > 8
    if not np.isfinite(z).all() or len(np.unique(event)) != 2:
        raise ValueError("invalid event training sample")
    return z, event


def fit(x, y, train):
    from sklearn.ensemble import HistGradientBoostingClassifier

    z, event = draw(x, y, train)
    print("training sample, events", len(z), event.sum(), flush=True)
    return {
        k: HistGradientBoostingClassifier(
            max_leaf_nodes=7,
            max_iter=48,
            learning_rate=0.1,
            min_samples_leaf=500,
            early_stopping=False,
            random_state=2020,
        ).fit(predictors(z, k), event)
        for k in METHODS
    }


def predict(models, z):
    if not np.isfinite(z).all():
        raise ValueError("missing evaluation predictors")
    return {
        k: model.predict_proba(predictors(z.reshape(-1, 11), k))[:, 1].reshape(z.shape[:2])
        for k, model in models.items()
    }


def metrics(y, p):
    good = np.isfinite(y)
    if (
        y.shape != p.shape
        or not good.any(0).all()
        or not np.isfinite(p[good]).all()
        or (p[good] < 0).any()
        or (p[good] > 1).any()
    ):
        raise ValueError("incomplete event predictions")
    event = y > 8
    flags = p >= 0.5
    err = np.where(good, p - event, np.nan)
    hits = int((flags & event).sum())
    false = int((flags & good & ~event).sum())
    return dict(
        n=good.sum(),
        events=event.sum(),
        expected=p[good].sum(),
        hits=hits,
        false=false,
        brier=np.nanmean(err**2),
        site_brier=np.nanmean(err**2, axis=0).mean(),
        frequency_mae=100 * abs(np.nanmean(err, axis=0)).mean(),
    )


def compare(y, p, q, e, n, year, when):
    rows = (when - np.datetime64(f"{year}-01-01T01")) // HOUR
    if (
        (np.diff(rows) <= 0).any()
        or rows.min() < 0
        or rows.max() >= (8784 if year == 2020 else 8760)
    ):
        raise ValueError("overlapping hours or dates outside year")

    def expand(v):
        a = np.full((8784 if year == 2020 else 8760, len(e)), np.nan)
        a[rows] = v
        return a

    obs = expand(np.where(np.isfinite(y), y > 8, np.nan))
    a, b = map(expand, (p, q))
    brier = paired_changes(obs * 0, (a - obs) ** 2, (b - obs) ** 2, e, n, seed=year).iloc[[0]]
    freq = paired_changes(obs, a, b, e, n, seed=year).iloc[[1]]
    return pd.concat(
        [brier.assign(metric="site_brier"), freq.assign(metric="frequency_mae_fraction")]
    )


def score(h, gp, year, ids, when, z, probs):
    kind = "development" if year == 2020 else "transfer"
    archive = h / f"corridor-{kind}-8893511/predictions-{year}.npz"
    if digest(archive) != PREDICTIONS[year]:
        raise ValueError("changed directional comparison")
    obs, center, conditional, raw, tpi, sites = read(h, year)
    np.testing.assert_array_equal(sites, ids)
    with np.load(archive) as a:
        for k, v in dict(
            obs=obs, ids=ids, ending=when, conditional=center, rea=raw, tpi=tpi
        ).items():
            np.testing.assert_array_equal(a[k], v)
        np.testing.assert_array_equal(z[..., 1], raw)
        mean = a["gp"]
        np.testing.assert_array_equal(z[..., 0], mean.astype("f4"))
        if year == 2020:
            _, _, m, mu, sd, _, meta = point_fields(h, gp, year)
            np.testing.assert_array_equal(m[:-2], mean)
            mu, sd = mu[:-2], sd[:-2]
            e, n = meta[1:3]
        else:
            with np.load(sealed(h / CASES[year][1], "sample")) as b:
                np.testing.assert_array_equal(b["ending_utc"], when)
                np.testing.assert_array_equal(b["ids"], ids)
                np.testing.assert_array_equal(b["dated"], mean)
                mu, sd = verify(gp, mean, b["lower"], b["upper"])
                e, n = b["e"], b["n"]
        probs.update(conditional=conditional)
        for k in ("directional", "blend"):
            probs["shift_" + k] = probability(gp, mu, sd, 8 + mean - a[k])
        for k in ("mlwind", "rea", "blend", "directional", "hicar"):
            if k in a:
                if not np.isfinite(a[k][np.isfinite(obs)]).all():
                    raise ValueError("missing deterministic estimate")
                probs["binary_" + k] = (a[k] > 8).astype(float)
    summarize(year, ids, when, obs, tpi, e, n, probs)


def summarize(year, ids, when, obs, tpi, e, n, probs):
    save(Path(f"events-{year}.npz"), ids=ids, ending=when, obs=obs, tpi=tpi, **probs)
    groups = dict(all=np.ones(len(ids), bool), high=tpi > 50, valley=tpi < -50)
    groups.update({name: ids == name for name in ids})
    stats = []
    for k, p in probs.items():
        for label, mask in groups.items():
            stats.append(dict(group=label, method=k, **metrics(obs[:, mask], p[:, mask])))
    pd.DataFrame(stats).to_csv(f"scores-{year}.csv", mode="x", index=False)
    pairs = []
    controls = ["conditional", "scalar", "shift_blend", "shift_directional"]
    if "standard" in probs:
        controls.append("standard")
    for k in controls:
        pairs.append(
            compare(obs, probs["directional"], probs[k], e, n, year, when).assign(control=k)
        )
    pd.concat(pairs).to_csv(f"paired-{year}.csv", mode="x", index=False)
    print(year, "evaluated", np.isfinite(obs).sum(), flush=True)


def buffer_score(h, gp, year, ids, when, z, models, keep):
    job, ref_sha, standard_sha = {
        2019: (
            6034856,
            "7b6d801b109431ed7c75ee61dcd7460f67656f6c76e28efb968e10033c910338",
            "5a808577fd49abbf1480c3d22d491e27fa648681bfda8918969f833602eb4f76",
        ),
        2023: (
            6034857,
            "56d8d55d997b564fa5a7eb3df49aadfc3f2f77b701bb86c895d80d6e2e230084",
            "17586116a664f63e0dc99c0fe6fc23a8ab3aca6c3d345f449849fe1c527188c1",
        ),
    }[year]
    inputs, source, sha, *_ = CASES[year]
    d, plan, good = checked(h.parent, h / inputs / "inputs.npz", h / source, "year", year)
    ref = h / f"corridor-buffer-ef42fb5/buffer-{year}.npz"
    standard = h / f"event-transfer-c31ebb2/events-{year}.npz"
    control = h / f"conditional-buffer-8230286/{year}/prediction.npz"
    if (
        digest(sealed(h / source, "sample")),
        digest(plan),
        digest(ref),
        digest(standard),
        digest(control),
    ) != (sha, PLANS[year], ref_sha, standard_sha, PRIOR[year]):
        raise ValueError("changed buffer controls")
    folder = h / f"point_year-{job}"
    full, _ = buffer_sample(folder, "year", year, d, gp)
    obs = np.where(good, d["obs"], np.nan)
    with np.load(plan) as p, np.load(ref) as a, np.load(control) as c, np.load(standard) as b:
        np.testing.assert_array_equal(p["buffered"], keep)
        for k in [full, a, c, b]:
            np.testing.assert_array_equal(k["ids"], ids)
            np.testing.assert_array_equal(k["ending"] if "ending" in k else k["ending_utc"], when)
        for k in [a, b]:
            np.testing.assert_array_equal(k["obs"], obs)
        if c["training_sha"] != BUFFER or c["sample_sha"] != digest(sealed(folder, "sample")):
            raise ValueError("different calibration")
        mean, raw, tpi, mu, sd = [full[k] for k in ("buffered", "station_rea", "tpi", "mu", "sd")]
        np.testing.assert_array_equal(a["gp"], mean)
        np.testing.assert_array_equal(a["blend"], 0.75 * mean + 0.25 * raw)
        z[..., 0] = mean
        probs = predict(models, z)
        probs["standard"] = b["directional"]
        cm, cs = correct(c["table"], mean, raw, tpi, mu, sd)
        np.testing.assert_array_equal(gp.moments(cm, cs)[0], c["speed"])
        probs["conditional"] = probability(gp, cm, cs, 8.0)
        for name in ("directional", "blend"):
            probs["shift_" + name] = probability(gp, mu, sd, 8.0 + mean - a[name])
    summarize(year, ids, when, obs, tpi, d["e"], d["n"], probs)


def run(h, mode):
    import sklearn

    print("scikit-learn", sklearn.__version__, flush=True)
    gp, ids, when, x, y, test, geo = setup(h)
    if mode == "development":
        output = {k: np.full(test.shape[:2], np.nan) for k in METHODS}
        covered = np.zeros(len(when), int)
        for train, hold in blocks(when):
            covered[hold] += 1
            for k, p in predict(fit(x, y, train), test[hold]).items():
                output[k][hold] = p
        if not (covered == 1).all():
            raise ValueError("missing or repeated quarter")
        score(h, gp, 2020, ids, when, test, output)
    elif mode in ("transfer", "buffer"):
        start = when - HOUR
        train = (start >= np.datetime64("2020-01-08")) & (start < np.datetime64("2020-12-31T22"))
        if train.sum() != 8590:
            raise ValueError("wrong training dates")
        if mode == "buffer":
            keep = buffered(h, gp, ids, when, x, y, train)
        models = fit(x, y, train)
        for year in (2019, 2023):
            times, z, _ = transfer(h, year, ids, geo, gp)
            if mode == "buffer":
                buffer_score(h, gp, year, ids, times, z, models, keep)
            else:
                score(h, gp, year, ids, times, z, predict(models, z))
    else:
        raise ValueError("expected development, transfer or buffer")


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
