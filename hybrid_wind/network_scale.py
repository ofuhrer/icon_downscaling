"""Can the 2020 reporting adjustment be estimated away from calibration sites?"""

from itertools import product
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from scipy.linalg import cho_factor, cho_solve
from scipy.spatial.distance import cdist

from .annual import paired_changes
from .corridor_exposure_score import calendar
from .dense_score import speed_metrics
from .network_change import read
from .produce import digest
from .replay import save

ATLAS = "40f8a1d55da91ccb0058d62035618309e37814b4d016bf2dd1a1beb15cf95949"


def kernel(x, z, lengths):
    d = cdist(x / lengths, z / lengths, "sqeuclidean")
    d *= -0.5
    return np.exp(d, out=d)


def fit(x, y, lengths, noise):
    """Return Gaussian kernel coefficients and exact leave-one-out predictions."""
    k = kernel(x, x, lengths)
    k.flat[:: len(x) + 1] += noise
    precision = cho_solve(cho_factor(k), np.eye(len(x)))
    coef = precision @ y
    return coef, y - coef / np.diag(precision)[:, None]


def factors(x, model):
    if not np.isfinite(x).all():
        raise ValueError("missing terrain")
    log = kernel(x, model["coords"], model["lengths"]) @ model["coef"]
    return np.exp(np.clip(log, model["lower"], model["upper"]))


def train(x, dated, early, src):
    if (
        not np.isfinite(x).all()
        or not np.isfinite(dated + early).all()
        or np.any(np.minimum(dated, early) <= 0)
    ):
        raise ValueError("invalid atlas")
    use = np.ones(len(x), bool)
    use[src] = False
    y = np.log(dated / early)
    ref = np.abs(early[use] - dated[use]).mean(0)
    print("Identity", use.sum(), ref)
    scores = []
    best = ref[1]
    model = None
    for h, v, t, nugget in product(
        (0.5, 0.75, 1, 1.25), (0.5, 1, 2), (np.inf, 100, 50), (0.05, 0.25, 1)
    ):
        lengths = np.array([14569.5 * h, 8150.3 * h, 231.3 * v, t, t / 2])
        coef, loo = fit(x, y, lengths, nugget)
        score = np.abs(early[use] * np.exp(loo[use]) - dated[use]).mean(0)
        scores.append(dict(h=h, v=v, t=t, nugget=nugget, gp=score[0], directional=score[1]))
        if score[1] < best:
            best = score[1]
            model = dict(
                coords=x, lengths=lengths, coef=coef, lower=y.min(0), upper=y.max(0), noise=nugget
            )
    scores = pd.DataFrame(scores).sort_values("directional")
    scores.to_csv("tuning.csv", index=False, mode="x")
    print(scores.head(4))
    if model is None:
        raise ValueError("no gain over identity")
    return model


def run(h):
    path = h / "atlas-388b68e/year.npz"
    if digest(path) != ATLAS:
        raise ValueError("incorrect atlas")
    with np.load(path) as a:
        n = len(a["names"])
        ids = a["ids"]
        if (n, len(ids), len(np.unique(a["src"]))) != (489, 48, 121) or set(a["names"]) & set(ids):
            raise ValueError("incorrect split")
        model = train(a["coords"][:n], a["dated"][:n], a["early"][:n], a["src"])
        save(Path("scale.npz"), **model, names=a["names"])
        with np.load("scale.npz") as m:
            scale = factors(a["coords"][n:], dict(m))
        print("Scale range", scale.min(0), scale.max(0))
        for key, f in [("early", 1), ("spatial", scale)]:
            print("2020", key, np.abs(a["early"][n:] * f - a["dated"][n:]).mean(0))
        direct = a["dated"][n:, 1] / a["early"][n:, 1]
    rows = []
    sites = []
    paired = []
    for year in (2019, 2023):
        p, good, a = read(h, year)
        np.testing.assert_array_equal(ids, p["ids"])
        np.testing.assert_allclose(a["early"] * direct, a["early_scaled"], rtol=1e-6)
        obs = np.where(good, p["obs"], np.nan)
        _, full = calendar(year, a["ending"], obs)
        predictions = dict(
            dated=a["dated"],
            early=a["early"],
            spatial=a["early"] * scale[:, 1],
            direct=a["early_scaled"],
        )
        for key, pred in predictions.items():
            shift = (pred - a["dated"]).mean(0)
            rows.append(
                dict(
                    year=year,
                    method=key,
                    shift=abs(shift).mean(),
                    max=abs(shift).max(),
                    over=(abs(shift) > 0.1).sum(),
                    ricken=shift[ids == "MMRIC"].item(),
                    **speed_metrics(obs, pred),
                )
            )
            sites.append(
                pd.DataFrame(dict(year=year, method=key, site=ids, shift=shift, scale=scale[:, 1]))
            )
        paired.append(
            paired_changes(
                full(obs), full(predictions["spatial"]), full(a["early"]), p["e"], p["n"], seed=year
            ).assign(year=year)
        )
    for name, data in [
        ("scores", pd.DataFrame(rows)),
        ("paired", pd.concat(paired)),
        ("sites", pd.concat(sites)),
    ]:
        data.to_csv(name + ".csv", mode="x", index=False)
        if name != "sites":
            print(data.round(6).to_string(index=False))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
