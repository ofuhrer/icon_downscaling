"""Repeat the 2020 correction with a 10 km exclusion in fitting and hourly conditioning."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist

from .additional_reports import NETWORK
from .annual import paired_changes
from .conditional import HOUR
from .conditional_score import validate_training
from .conditional_transfer import CASES, compare_vectors
from .corridor import fit, predict
from .corridor_score import setup, transfer
from .daily import sealed
from .dense_score import speed_metrics
from .network_spread import PLAN
from .point_year import PLANS
from .produce import digest
from .reference_scores import checked
from .replay import save

BUFFER = "946675c5aa4939e370d00e604f4b8c4914d5f9714267670184a7901d0466c662"
ORIGINAL = {
    2019: "5558e2ce76ebfc3e7ee057321041270449f7ff3c1766960d8e36c2b560213c5c",
    2023: "41ed2f4f0fcdf8598d258256c79c11e42c30735f56c6bc8c82acedffb3e29e8b",
}
PRIOR = {
    2019: "b786f8616125e96f77eb040eec9e187c994b0644508d46a6d5ac4017d52af81b",
    2023: "5fbd29b5f4b8401e281d80e14a78a1fe580c786c2f472246e8e7104b9a86bc88",
}


def distant(coords, tests):
    if any(
        a.ndim != 2 or a.shape[1] != 2 or not len(a) or not np.isfinite(a).all()
        for a in (coords, tests)
    ):
        raise ValueError("invalid site coordinates")
    return cdist(coords, tests).min(axis=1) >= 10000


def buffered(h, gp, ids, when, x, y, train):
    net = h / "network20-ba07284/context-2020.npz"
    plan = h / "quality-747e56d/plan-2020.npz"
    source = h / "conditional-buffer-8230286/training.npz"
    meta = h / "stations_metadata.csv"
    if (digest(net), digest(plan), digest(source)) != (NETWORK, PLAN, BUFFER):
        raise ValueError("changed training inputs")
    with (
        np.load(net) as d,
        np.load(plan) as p,
        np.load(source) as b,
        np.load(h / "extra-689e7db/extra.npz") as extra,
        np.load(h.parent / "sek2020/annual-context.npz") as a,
    ):
        if digest(meta) != p["inputs"][-2]:
            raise ValueError("changed coordinates")
        df = pd.read_csv(meta).set_index("station", verify_integrity=True)
        learn = np.r_[p["context"], extra["ids"]]
        xy = df[["x", "y"]]
        far = distant(xy.loc[learn].to_numpy(), xy.loc[ids].to_numpy())
        n = len(p["context"])
        for field in (p["buffered"], b["buffered"]):
            np.testing.assert_array_equal(far[:n], field)
        for field in (p["context"], b["context"]):
            np.testing.assert_array_equal(d["context"], field)
        np.testing.assert_array_equal(b["ids"], ids)
        np.testing.assert_array_equal(b["ending"], when)
        rows = np.searchsorted(d["ending"], when)
        np.testing.assert_array_equal(d["ending"][rows], when)
        reports = np.where(far[:n], d["y"][rows], np.nan)
        values = b["mean"]
        np.testing.assert_array_equal(np.isfinite(values), np.isfinite(reports))
        np.testing.assert_array_equal(y[:, :n][np.isfinite(values)], reports[np.isfinite(values)])
        x[:, :n, 0] = values
        # Additional sites never condition the GP. Recalculate their offset
        # with all nearby reports withheld, even for sites outside the buffer.
        subset = np.flatnonzero(far[n:]) + n
        cols = pd.Index(a["context"]).get_indexer(np.r_[learn[:n], learn[subset]])
        if cols.min() < 0:
            raise ValueError("unrecognized development site")
        x[:, n:, 0] = np.nan
        times = np.flatnonzero(train)
        ix = (when[times] - np.datetime64("2020-01-01T01")) // HOUR
        np.testing.assert_array_equal(
            np.datetime64("2020-01-01T00") + a["t"][ix] * HOUR, when[times]
        )
        features = np.empty((len(ix), len(cols), len(gp.names)), dtype="f4")
        for j, name in enumerate(gp.names):
            features[:, :, j] = np.broadcast_to(a[name], (8784, 768))[np.ix_(ix, cols)]
        np.testing.assert_array_equal(
            features[:, :, gp.names.index("NWP_WSPEED_10M_AV")],
            x[np.ix_(times, np.r_[np.arange(n), subset])][..., 1],
        )
        print("surviving potential context / additional", far[:n].sum(), len(subset), flush=True)
        for pos, (i, fields) in enumerate(zip(times, features, strict=True)):
            if pos % 720 == 0:
                mean, _, _ = gp.leave_one_out(fields[:n], reports[i])
                np.testing.assert_array_equal(mean, values[i, np.isfinite(reports[i])])
            ctx = gp.condition(fields[:n], reports[i], "observed")
            estimate = gp.predict(ctx, fields[n:])[0]
            x[i, subset, 0] = np.where(np.isfinite(y[i, subset]), estimate, np.nan)
        if np.isfinite(x[:, ~far, 0]).any():
            raise ValueError("calibration used a close site")
        return far[:n]


def run(h):
    gp, ids, when, x, y, _, geo = setup(h)
    train = (when - HOUR >= np.datetime64("2020-01-08")) & (
        when - HOUR < np.datetime64("2020-12-31T22")
    )
    if train.sum() != 8590:
        raise ValueError("invalid training dates")
    keep = buffered(h, gp, ids, when, x, y, train)
    models = fit(x, y, train)
    metrics, changes = [], []
    for year, (inputs, source, sha, vector, vsha) in CASES.items():
        times, z, _ = transfer(h, year, ids, geo, gp)
        d, plan, valid = checked(h.parent, h / inputs / "inputs.npz", h / source, "year", year)
        if digest(plan) != PLANS[year] or digest(sealed(h / source, "sample")) != sha:
            raise ValueError("changed verification split")
        prior = h / f"conditional-buffer-8230286/{year}/prediction.npz"
        full = h / f"corridor-transfer-8893511/predictions-{year}.npz"
        if (digest(prior), digest(full)) != (PRIOR[year], ORIGINAL[year]):
            raise ValueError("changed controls")
        obs = np.where(valid, d["obs"], np.nan)
        with np.load(plan) as p, np.load(prior) as c, np.load(full) as ref:
            np.testing.assert_array_equal(p["buffered"], keep)
            np.testing.assert_array_equal(p["context"], validate_training(h)[0]["context"])
            np.testing.assert_array_equal(ref["obs"], obs)
            np.testing.assert_array_equal(ref["ending"], times)
            np.testing.assert_array_equal(c["ending_utc"], times)
            for other in (c["ids"], ref["ids"], d["ids"]):
                np.testing.assert_array_equal(other, ids)
            if c["training_sha"] != BUFFER:
                raise ValueError("different buffer")
            z[..., 0] = d["buffered"]
            result = predict(models, z)
            result.update(
                gp=d["buffered"],
                blend=0.75 * d["buffered"] + 0.25 * d["station_rea"],
                conditional=c["speed"],
                original=ref["directional"],
                mlwind=d["mlwind"],
            )
            groups = dict(
                all=np.ones(len(ids), bool),
                balanced=p["balanced"],
                high=d["tpi"] > 50,
                valley=d["tpi"] < -50,
                ground=p["ground"],
            )
            count = len(p["ending_utc"])
        for group, mask in groups.items():
            for name, val in result.items():
                metrics.append(
                    dict(
                        year=year,
                        group=group,
                        sites=mask.sum(),
                        method=name,
                        **speed_metrics(obs[:, mask], val[:, mask]),
                    )
                )
        save(Path(f"buffer-{year}.npz"), ids=ids, ending=times, obs=obs, **result)
        v = compare_vectors(h / vector / "vector_year.npz", vsha, d, result)
        v.to_csv(f"vectors-{year}.csv", mode="x", index=False)

        def expand(a):
            return np.pad(a, ((0, count - len(times)), (0, 0)), constant_values=np.nan)

        for name in ["blend", "conditional", "aloft", "original", "mlwind"]:
            delta = paired_changes(
                expand(obs),
                expand(result["directional"]),
                expand(result[name]),
                d["e"],
                d["n"],
                seed=year,
            )
            changes.append(delta.assign(year=year, control=name))
    pd.concat(changes).to_csv("changes.csv", index=False, mode="x")
    result = pd.DataFrame(metrics)
    result.to_csv("scores.csv", index=False, mode="x")
    print(result[result.group == "all"].round(4).to_string(index=False))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
