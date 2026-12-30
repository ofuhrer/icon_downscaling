"""How often is mean hourly station wind above 8 m/s? Compare expectation and event counts."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.special import ndtr

from .annual import paired_changes
from .daily import sealed
from .holdout import MODEL, PLAN
from .network_spread import PLAN as CONTROL
from .network_spread import REFERENCE
from .portable import Frozen
from .produce import digest
from .variance import intervals
from .vector_reference import POINT


def latent(gp, speed):
    return -np.log(gp.a / speed - gp.c) / gp.b


def probability(gp, mu, sd, threshold):
    """Probability of exceeding a scalar or cell-specific threshold in physical units."""
    t = np.broadcast_to(threshold, mu.shape)
    if (
        sd.shape != mu.shape
        or not np.isfinite(t + mu + sd).all()
        or np.any(sd <= 0)
        or min(gp.a, gp.b, gp.c) <= 0
    ):
        raise ValueError("invalid transformed wind distribution")
    use = (t > 0) & (t < gp.a / gp.c)
    out = (t <= 0).astype(float)
    out[use] = ndtr((mu[use] - latent(gp, t[use])) / sd[use])
    return out


def verify(gp, speed, lo, hi):
    # Recover the parameters from the archived double-precision quantiles.
    if not ((lo > 0) & (lo < hi) & (hi < gp.a / gp.c)).all():
        raise ValueError("unusable GP quantiles")
    a, b = latent(gp, lo), latent(gp, hi)
    mu, sd = (a + b) / 2, (b - a) / (2 * 1.6448536269514722)
    np.testing.assert_allclose(gp.moments(mu, sd)[0], speed, rtol=0, atol=1.0e-8)
    return mu, sd


def assess(gp, obs, tpi, mean, mu, sd, centres, *, annual=None):
    if (
        not np.isfinite(mean).all()
        or np.isinf(obs).any()
        or obs.shape != mean.shape
        or obs.shape != mu.shape
        or not np.isfinite(tpi).all()
    ):
        raise ValueError("wrong observation support")
    actual = obs > 8
    valid = np.isfinite(obs)
    bins = np.array([0.0, 0.01, 0.05, 0.1, 0.25, 0.5, 0.75, 1.0])
    rows, frequency, reliability, changes = [], [], [], []
    for name, mid in centres.items():
        if mid.shape != mean.shape or not np.isfinite(mid).all() or (mid < 0).any():
            raise ValueError("unusable speed")
        # Translate the GP by the candidate's speed increment. Truncation
        # at zero cannot change exceedances of a positive threshold.
        prob = probability(gp, mu, sd, 8.0 + mean - mid)
        direct = (mid > 8).astype(float)
        for label, group in [
            ("all", np.ones_like(tpi, bool)),
            ("high", tpi > 50),
            ("valley", tpi < -50),
        ]:
            ix = valid & group
            if not ix.any():
                continue
            obs_rate = actual[ix].mean()
            for method, p in (("threshold", direct), ("probability", prob)):
                v = p[ix]
                # Subset each station's rates to its exact matched hours.
                diff = np.where(ix, p - actual, 0).sum(0) / np.maximum(ix.sum(0), 1)
                rows.append(
                    dict(
                        centre=name,
                        method=method,
                        group=label,
                        n=ix.sum(),
                        observed=actual[ix].sum(),
                        expected=v.sum(),
                        rate=obs_rate,
                        estimate=v.mean(),
                        site_mae=abs(diff[ix.any(0)]).mean(),
                        brier=((v - actual[ix]) ** 2).mean(),
                    )
                )
            for i, (a, b) in enumerate(zip(bins[:-1], bins[1:])):
                keep = ix & (prob >= a) & ((prob <= b) if b == 1 else (prob < b))
                if keep.any():
                    reliability.append(
                        dict(
                            centre=name,
                            group=label,
                            low=a,
                            high=b,
                            n=keep.sum(),
                            estimate=prob[keep].mean(),
                            observed=actual[keep].mean(),
                        )
                    )
        if annual is not None:
            ids, e, n, rows_utc, year = annual
            total = 8784 if year == 2020 else 8760
            if (
                len(np.unique(rows_utc)) != len(obs)
                or rows_utc.min() < 0
                or rows_utc.max() >= total
            ):
                raise ValueError("invalid calendar")
            y = np.full((total, len(ids)), np.nan)
            y[rows_utc] = np.where(valid, actual, np.nan)

            def expand(x):
                out = np.full_like(y, np.nan)
                out[rows_utc] = x
                return out

            rates = paired_changes(y, expand(prob), expand(direct), e, n, seed=year)
            changes.append(rates.iloc[[1]].assign(centre=name, metric="absolute_frequency_error"))
            bs = paired_changes(
                y * 0, (expand(prob) - y) ** 2, (expand(direct) - y) ** 2, e, n, seed=year
            )
            changes.append(bs.iloc[[0]].assign(centre=name, metric="brier"))
            for k, site in enumerate(ids):
                ok = valid[:, k]
                frequency.append(
                    dict(
                        centre=name,
                        site=site,
                        tpi=tpi[k],
                        n=ok.sum(),
                        observed=actual[ok, k].sum(),
                        expected=prob[ok, k].sum(),
                        direct=direct[ok, k].sum(),
                    )
                )
    return (
        pd.DataFrame(rows),
        pd.DataFrame(reliability),
        pd.DataFrame(frequency),
        pd.concat(changes) if changes else pd.DataFrame(),
    )


def point_fields(h, gp, year):
    if year == 2020:
        path = h / "network-width-1fbb78a/year.npz"
        if digest(path) != "e3ab7893dc241538805504ee44ff796e0a5b9522823ae99474f29d10a30573b7":
            raise ValueError("wrong development sample")
        with np.load(path) as d:
            if d["reference"] != REFERENCE or d["plan"] != CONTROL or d["model"] != MODEL:
                raise ValueError("wrong model")
            speed, mu, sd = np.moveaxis(d["dated"], 1, 0)
            verify(gp, speed, *intervals(gp, mu, sd))
            obs, tpi, raw = d["obs"], d["tpi"], d["raw"]
            rows = (d["ending_utc"] - np.datetime64("2020-01-01T01")) // np.timedelta64(1, "h")
            annual = (d["ids"], d["e"], d["n"], rows, 2020)
    elif year == 2019:
        path = sealed(h / "point_year-6033949", "sample")
        plan = h / "quality-reserved-747e56d/plan-2019.npz"
        if digest(path) != POINT or digest(plan) != PLAN:
            raise ValueError("wrong replay")
        with np.load(path) as d, np.load(plan) as p:
            for k in ["ids", "ending_utc"]:
                np.testing.assert_array_equal(d[k], p[k])
            speed = d["dated"]
            mu, sd = verify(gp, speed, d["lower"], d["upper"])
            obs, tpi, raw = np.where(p["good"], d["obs"], np.nan), d["tpi"], d["station_rea"]
            annual = (d["ids"], d["e"], d["n"], np.arange(8760), 2019)
    else:
        raise ValueError("unknown year")
    return obs, tpi, speed, mu, sd, raw, annual


def controls(h, gp, year):
    obs, tpi, speed, mu, sd, raw, annual = point_fields(h, gp, year)
    return assess(
        gp, obs, tpi, speed, mu, sd, dict(gp=speed, blend=0.75 * speed + 0.25 * raw), annual=annual
    )


def projected(h, gp, year):
    if year == 2020:
        sources = [(6033587, "febdaily-fe5b925"), (6033588, "juldaily-be8b520")]
        inputs = []
        with np.load(h / "calibration-d1b7f5d/locations.npz") as c:
            test = c["test"]
            for job, name in sources:
                with (
                    np.load(sealed(h / f"intervals-{job}", "sample")) as p,
                    np.load(h / name / "paired.npz") as a,
                ):
                    np.testing.assert_array_equal(p["ids"][test], a["ids"])
                    for k in ("ending_utc", "posterior_sha"):
                        np.testing.assert_array_equal(a[k], p[k])
                    np.testing.assert_array_equal(a["gp"], p["gp"][:, test])
                    inputs.append(dict(a, mu=p["mu"][:, test], sd=p["sd"][:, test]))
    else:
        inputs = []
        with np.load(h / "quarter-a7e3f15/quarter.npz") as combined:
            for i, job in enumerate([6033682, 6033793, 6033880, 6033795]):
                ix = slice(i * 24, i * 24 + 24)
                with np.load(sealed(h / f"holdout-{job}", "sample")) as a:
                    np.testing.assert_array_equal(combined["ids"], a["ids"])
                    for k in ("gp", "hybrid", "rea", "ending_utc", "lower", "upper"):
                        np.testing.assert_array_equal(combined[k][ix], a[k])
                    inputs.append(dict(a, obs=combined["obs"][ix]))

    def stack(k):
        return np.concatenate([p[k] for p in inputs])

    for p in inputs:
        for k in ["ids", "tpi"]:
            np.testing.assert_array_equal(inputs[0][k], p[k])
    speed, mu, sd = map(stack, ["gp", "mu", "sd"])
    np.testing.assert_allclose(speed, gp.moments(mu, sd)[0], atol=1.0e-5, rtol=0)
    return assess(
        gp,
        stack("obs"),
        inputs[0]["tpi"],
        speed,
        mu,
        sd,
        dict(gp=speed, blend=0.75 * speed + 0.25 * stack("rea"), hybrid=stack("hybrid")),
    )


def run(h, year):
    path = h / "portable-be2fa5e/frozen.npz"
    if digest(path) != MODEL or year not in (2019, 2020):
        raise ValueError("invalid model or year")
    gp = Frozen(path)
    for name, method in [("days", projected), ("year", controls)]:
        result = method(h, gp, year)
        print(year, name)
        for suffix, data in zip(["scores", "bins", "sites", "changes"], result, strict=True):
            if not data.empty:
                data.to_csv(f"{name}_{suffix}.csv", mode="x", index=False)
        print(result[0].query("group == 'all'").round(5).to_string(index=False), flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]), int(sys.argv[2]))
