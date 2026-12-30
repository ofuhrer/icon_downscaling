"""Paired weather resampling of the 2020 station-network replays."""

from pathlib import Path
import sys
import numpy as np


def weights(replicates=2000):
    """Circular weeks on the real calendar. Missing hours stay missing."""
    rng = np.random.default_rng(2020)
    starts = rng.integers(0, 366, (replicates, 53, 1))
    days = ((starts + np.arange(7)) % 366).reshape(replicates, -1)[:, :366]
    return np.vstack([np.ones(366), *[np.bincount(s, minlength=366) for s in days]])


def scores(model, obs, days, groups):
    if (
        model.shape != obs.shape
        or model.shape[0] != 8784
        or np.any(np.isfinite(obs) & ~np.isfinite(model))
    ):
        raise ValueError("invalid paired sample")
    valid = np.isfinite(obs)

    def add(v):
        return days @ np.where(valid, v, 0).reshape(366, 24, -1).sum(axis=1, dtype=float)

    n = add(valid)
    if not (n > 0).all():
        raise ValueError("empty station")
    mae = add(abs(model - obs)) / n
    annual = abs(add(model - obs) / n)
    hits = add((model > 8) & (obs > 8)).sum(1)
    union = add((model > 8) | (obs > 8)).sum(1)
    if not (union > 0).all():
        raise ValueError("no exceedances")
    return {
        **{k: mae[:, sel].mean(1) for k, sel in groups.items()},
        "annual": annual.mean(1),
        "CSI": hits / union,
    }


def compare(source, path):
    with (
        np.load(source / "annual-target.npz") as t,
        np.load(source / "annual-context.npz") as c,
        np.load(path) as a,
    ):
        use = (t["smn"] | t["spn"]).astype(bool)
        np.testing.assert_array_equal(c["ids"], t["ids"])
        np.testing.assert_array_equal(a["ids"], t["ids"][use])
        hours = a["hours"] - 1
        np.testing.assert_array_equal(hours, np.delete(np.arange(8784), np.s_[59 * 24 : 60 * 24]))
        np.testing.assert_array_equal(t["t"][hours], hours + 1)
        y = t["obs"][:, use].astype(float)
        y[59 * 24 : 60 * 24] = np.nan
        if np.isfinite(y).sum() != 402770:
            raise ValueError("support")
        tpi = c["TOPO_TPI_2000M"][0, -len(use) :][use]
        groups = dict(all=np.ones(len(tpi), bool), high=tpi > 50, low=tpi < -50)
        days = weights()
        results = {}
        rea = t["rea"][:, use].astype(float)
        results["rea"] = scores(rea, y, days, groups)
        for name in ["full", "dated", "early", "core"]:
            model = np.full_like(y, np.nan)
            model[hours] = a[name][:, 0]
            results[name] = scores(model, y, days, groups)
            if name == "dated":
                results["blend"] = scores(0.75 * model + 0.25 * rea, y, days, groups)
        for name, ref in [
            ("dated", "full"),
            ("early", "dated"),
            ("core", "dated"),
            ("blend", "dated"),
            ("blend", "rea"),
        ]:
            print(name, "minus", ref)
            for key, value in results[name].items():
                d = value - results[ref][key]
                print(key, round(value[0], 6), round(d[0], 6), np.quantile(d[1:], [0.025, 0.975]))


if __name__ == "__main__":
    compare(*map(Path, sys.argv[1:]))
