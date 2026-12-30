"""Reconstruct frozen native GP uncertainty at selected 250 m product cells."""

import hashlib
from pathlib import Path
import re
import sys
import numpy as np

from .daily import sealed
from .daily_product import indices, sample_cycle, validate
from .first_day import sector
from .portable import Frozen
from .produce import digest
from .replay import save
from .variance import intervals


def calibrate(model, features, y):
    """Symmetric hourly half-width multipliers from simultaneous reporting sites."""
    multipliers = []
    counts = []
    for x, obs in zip(features, y, strict=True):
        speed, mu, sd = model.leave_one_out(x, obs)
        lower, upper = intervals(model, mu, sd)
        scores = abs(obs[np.isfinite(obs)] - speed) / (0.5 * (upper - lower))
        if not np.isfinite(scores).all() or len(scores) < 10:
            raise ValueError("insufficient reporting stations for interval calibration")
        multipliers.append(np.quantile(scores, 0.90, method="higher"))
        counts.append(len(scores))
    return dict(loo_factor=multipliers, loo_count=counts)


def predict(root, cycle, loc, posterior, expected):
    from analysis.wind2020.extract import B, chunk

    with np.load(posterior) as p:
        src = (cycle / "sources").read_text().splitlines()
        if (
            not re.fullmatch("[a-f0-9]{40}", src[0])
            or any(not re.fullmatch("[a-f0-9]{64}", s) for s in src[4:])
            or len(src) != 6
        ):
            raise ValueError("unrecognized cycle")
        repo = root / ("hybrid-" + src[0][:7])
        files = [repo / (sha + ".npz") for sha in src[4:]] + [
            root / "hybrid/withhold-6033154/grid.npz"
        ]
        if not all(k.with_suffix(".npz.ready").is_file() for k in files):
            raise ValueError("unpublished model or input")
        np.testing.assert_array_equal(p["inputs"][1:], [digest(k) for k in files])
        np.testing.assert_array_equal(p["inputs"][1:3], src[4:])
        j, i = indices(p, loc)
        terrain = B / "full_grid/switzerland/.support/sx_500m.zarr"
        y = chunk(terrain, "y")
        np.testing.assert_array_equal(chunk(terrain, "x"), p["x"])
        np.testing.assert_array_equal(np.sort(y), p["y"])
        np.testing.assert_array_equal(chunk(terrain, "azimuth"), np.arange(0, 360, 5))
        table = chunk(terrain, "SX_RADIUS500")[:, np.argsort(y)]
        if hashlib.sha256(np.ascontiguousarray(table)).hexdigest() != str(p["exposure_sha256"]):
            raise ValueError("different exposure table")
        sx = table[:, j, i]
        del table
    model = Frozen(files[1])
    with (
        np.load(files[0]) as s,
        np.load(files[2]) as topo,
        np.load(sealed(cycle, "cycle")) as weather,
    ):
        np.testing.assert_array_equal(s["ids"], weather["ids"])
        t = weather["ending_utc"]
        rows = np.searchsorted(s["ending_utc"], t)
        np.testing.assert_array_equal(s["ending_utc"][rows], t)
        y = s["y"][rows]
        n = len(s["ids"])
        if set(s["ids"]) & set(loc["ids"]) or not set(s["excluded"]) <= set(loc["excluded"]):
            raise ValueError("invalid exclusion")
        cols = np.r_[np.arange(n), n + (j // 4) * 370 + i // 4]
        features = np.empty((len(t), len(cols), len(model.names)), dtype="f4")
        az = sector(weather)[:, cols]
        for k, name in enumerate(model.names):
            if name.startswith("TOPO_"):
                features[:, :, k] = np.r_[s[name], topo[name][j, i]]
            elif name == "NWP_SX_500M_10M":
                features[:, :n, k] = s["sx"][np.arange(n), az[:, :n]]
                features[:, n:, k] = sx[az[:, n:], np.arange(len(i))]
            elif name.startswith("NWP_"):
                features[:, :, k] = weather[name][:, cols]
            else:
                features[:, :, k] = weather[name][:, None]
        adjustment = calibrate(model, features[:, :n], y)
        print("LOO count and multiplier ranges", [(min(v), max(v)) for v in adjustment.values()])
        result = np.stack(
            [
                model.predict(model.condition(x[:n], obs, "observed"), x[n:])
                for x, obs in zip(features, y)
            ]
        )
    speed, mu, sd = np.moveaxis(result, 1, 0)
    print("max absolute error vs published GP", abs(speed - expected).max(), flush=True)
    np.testing.assert_allclose(speed, expected, rtol=0, atol=1e-5)
    lo, hi = intervals(model, mu, sd)
    if not np.isfinite(lo + hi).all() or not ((lo >= 0) & (hi > lo)).all():
        raise ValueError("invalid interval")
    return dict(lower=lo, upper=hi, mu=mu, sd=sd, **adjustment)


def run(root, locfile, cycle, block=None):
    with np.load(locfile) as loc:
        with np.load(sealed(cycle, "posterior")) as p:
            ends = p["ending_utc"]
        samples, posterior = sample_cycle(cycle, loc, ends)
        out = dict(
            ids=loc["ids"],
            ending_utc=ends,
            locations_sha=digest(locfile),
            posterior_sha=digest(posterior),
            **samples,
        )
        if block is None:
            out.update(predict(root, cycle, loc, posterior, samples["gp"]))
        else:
            winds, _, sha = validate(block, None, posterior, loc, ends, None)
            out.update(winds, product_sha=sha)
        save(Path("sample.npz"), **out)
        print("checked", len(ends), len(loc["ids"]), digest(Path("sample.npz")))


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
