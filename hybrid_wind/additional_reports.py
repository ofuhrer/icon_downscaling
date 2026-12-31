"""Replay additional Swiss stations as calibration targets, never as simultaneous inputs."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional import DAYS, HOUR
from .conditional_score import validate_training
from .exceedance import latent
from .network_spread import PLAN, REFERENCE
from .produce import digest
from .replay import save
from .valley_exposure import ARCHIVE

NETWORK = "18cdf25ef6a2174224bc53582048c76f20e9c31cf882f86315693fc265c53504"


def extra_indices(context, ids, network, swiss):
    if (
        len(set(context)) != len(context)
        or len(set(network)) != len(network)
        or not set(network) <= set(context)
        or set(ids) & set(context)
        or swiss.dtype != bool
        or swiss.shape != context.shape
    ):
        raise ValueError("invalid station split")
    return np.flatnonzero(swiss & ~np.isin(context, network))


def run(h, pilot):
    training, gp = validate_training(h)
    archive = h.parent / "sek2020/annual-context.npz"
    net = h / "network20-ba07284/context-2020.npz"
    plan = h / "quality-747e56d/plan-2020.npz"
    control = h / "netcompare-36b1356/comparison.npz"
    meta = h / "stations_metadata.csv"
    if (digest(archive), digest(net), digest(plan), digest(control)) != (
        ARCHIVE["annual-context"],
        NETWORK,
        PLAN,
        REFERENCE,
    ):
        raise ValueError("wrong development sources")
    with np.load(archive) as a, np.load(net) as d, np.load(plan) as p, np.load(control) as ref:
        if digest(meta) != p["inputs"][-2]:
            raise ValueError("changed metadata")
        context = a["context"]
        metadata = pd.read_csv(meta).set_index("station", verify_integrity=True).loc[context]
        swiss = (metadata.smn | metadata.spn).to_numpy()
        np.testing.assert_array_equal(swiss, ~metadata.foreign.to_numpy())
        for name in [p["context"], training["context"]]:
            np.testing.assert_array_equal(d["context"], name)
        for name in [p["ids"], ref["ids"]]:
            np.testing.assert_array_equal(training["ids"], name)
        extra = extra_indices(context, a["ids"], d["context"], swiss)
        cols = pd.Index(context).get_indexer(d["context"])
        test = pd.Index(a["ids"]).get_indexer(training["ids"])
        if min(test) < 0 or len(extra) != 268:
            raise ValueError("unexpected site count")
        times = training["ending"]
        day = np.isin((times - HOUR).astype("datetime64[D]"), DAYS)
        rows = np.flatnonzero(day if pilot else np.ones_like(day))
        hours = ref["hours"][rows] - 1
        np.testing.assert_array_equal(d["ending"][hours], times[rows])
        np.testing.assert_array_equal(
            d["ending"][hours], np.datetime64("2020-01-01T00") + a["t"][hours]
        )
        n = len(cols)
        allcols = np.r_[cols, extra, len(context) + test]
        fields = np.empty((len(rows), len(allcols), len(gp.names)), dtype="f4")
        for j, k in enumerate(gp.names):
            fields[:, :, j] = np.broadcast_to(a[k], (8784, len(context) + len(a["ids"])))[
                np.ix_(hours, allcols)
            ]
        y = d["y"][hours]
        np.testing.assert_array_equal(
            y[np.isfinite(y)], a["y"][np.ix_(hours, cols)][np.isfinite(y)]
        )
        obs = a["y"][np.ix_(hours, extra)]
        valid = np.isfinite(obs)
        if np.isinf(obs).any() or not ((obs[valid] > 0) & (obs[valid] < gp.a / gp.c)).all():
            raise ValueError("invalid calibration observations")
        mean = np.full(obs.shape, np.nan)
        residual = np.full_like(mean, np.nan)
        check = ref["dated"][rows]
        for i, (x, values) in enumerate(zip(fields, y, strict=True)):
            state = gp.condition(x[:n], values, "observed")
            speed, mu, sd = gp.predict(state, x[n : n + len(extra)])
            mask = valid[i]
            mean[i, mask] = speed[mask]
            residual[i, mask] = (latent(gp, obs[i, mask].astype(float)) - mu[mask]) / sd[mask]
            if pilot or day[rows[i]] or i % 720 == 0:
                np.testing.assert_array_equal(gp.predict(state, x[n + len(extra) :]), check[i])
        top = fields[0, n : n + len(extra), gp.names.index("TOPO_TPI_2000M")]
        elev = fields[0, n : n + len(extra), gp.names.index("TOPO_DEM")]
        high = (top < -50) & (elev >= 2000)
        heights = metadata.height_above_ground.to_numpy()[extra]
        data = dict(
            ids=context[extra],
            ending=times[rows],
            mean=mean,
            residual=residual,
            tpi=top,
            elevation=elev,
            height=heights,
            raw=fields[:, n : n + len(extra), gp.names.index("NWP_WSPEED_10M_AV")],
        )
        print("extra, active, pairs", len(extra), valid.any(0).sum(), valid.sum())
        print(
            "upper, active, pairs, active 10 m",
            high.sum(),
            (high & valid.any(0)).sum(),
            valid[:, high].sum(),
            (high & valid.any(0) & (heights == 10)).sum(),
        )
        if not pilot:
            with np.load("pilot.npz") as prev:
                for k, value in data.items():
                    np.testing.assert_array_equal(
                        prev[k], value[day] if len(value) == len(day) else value
                    )
            print("exact overlap with both days")
        save(Path("pilot.npz" if pilot else "extra.npz"), **data)


if __name__ == "__main__":
    if sys.argv[2] not in ("pilot", "year"):
        raise ValueError("expected pilot or year")
    run(Path(sys.argv[1]), sys.argv[2] == "pilot")
