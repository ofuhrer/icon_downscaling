"""Test uncertainty transfer across disjoint sites and two disjoint weather days."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .daily import sealed
from .interval_transfer import evaluate
from .produce import digest
from .score_pair import spatial_difference


def factor(error, scale, cal):
    """Pooled empirical 90th percentile, without an independence assumption."""
    usable = np.isfinite(error) & cal[None, :]
    if not usable.any() or not (np.isfinite(scale[usable]) & (scale[usable] > 0)).all():
        raise ValueError("missing calibration scale")
    return np.quantile(abs(error[usable]) / scale[usable], 0.9, method="higher")


def hourly_factor(error, scale, cal):
    if error.shape != scale.shape or cal.shape != (error.shape[1],):
        raise ValueError("unmatched calibration sites")
    return np.array([factor(e[None], s[None], cal) for e, s in zip(error, scale)])[:, None]


def read(folder, intervals, wind):
    locations = folder / "locations.npz"
    with np.load(locations) as meta, np.load(sealed(intervals, "sample")) as p:
        date = str(p["ending_utc"][0])[:10]
        with np.load(folder / (date + ".npz")) as a:
            np.testing.assert_array_equal(p["ids"], meta["ids"])
            np.testing.assert_array_equal(a["ids"], p["ids"])
            np.testing.assert_array_equal(a["ending_utc"], p["ending_utc"])
            if str(p["locations_sha"]) != digest(locations) or len(p["ids"]) != len(set(p["ids"])):
                raise ValueError("different sites")
            out = {k: p[k] for k in ["ids", "gp", "lower", "upper", "ending_utc"]}
            out.update(obs=a["obs"], test=meta["test"], tpi=meta["tpi"], date=date)
        if wind:
            with np.load(sealed(wind, "sample")) as w:
                for k in ["ids", "locations_sha", "posterior_sha", "gp", "rea", "ending_utc"]:
                    np.testing.assert_array_equal(p[k], w[k])
                out["hybrid"] = w["hybrid"]
        return out


def compare(left, right):
    for key in ["ids", "test", "tpi"]:
        np.testing.assert_array_equal(left[key], right[key])
    if np.intersect1d(left["ending_utc"], right["ending_utc"]).size:
        raise ValueError("overlapping days")
    rows = []
    use = left["test"]
    if use.sum() != 48 or (~use).sum() != 41:
        raise ValueError("wrong development design")
    for p, q in [(left, right), (right, left)]:
        lower, upper = p["lower"], p["upper"]
        width = (upper - lower) * 0.5
        y = p["obs"]
        tpi = p["tpi"]
        for model in ["gp", "hybrid"]:
            if model not in p:
                continue
            center = p[model]
            shift = center - p["gp"]
            for case, source in [
                ("shift", None),
                ("other_day", q),
                ("same_day", p),
                ("same_hour", p),
            ]:
                if source is None:
                    m = 1.0
                    low, high = lower + shift, upper + shift
                else:
                    estimate = hourly_factor if case == "same_hour" else factor
                    m = estimate(
                        source[model] - source["obs"],
                        (source["upper"] - source["lower"]) * 0.5,
                        ~use,
                    )
                    low, high = center - m * width, center + m * width
                for group, sel in [
                    ("all", use),
                    ("high", use & (tpi > 50)),
                    ("low", use & (tpi < -50)),
                ]:
                    good = np.isfinite(y) & sel
                    rows.append(
                        dict(
                            date=p["date"],
                            method=model,
                            case=case,
                            group=group,
                            factor=np.mean(m),
                            min_factor=np.min(m),
                            max_factor=np.max(m),
                            **evaluate(y[good], low[good].clip(min=0), high[good]),
                        )
                    )
    df = pd.DataFrame(rows)
    print(df[df.group == "all"].round(4).to_string(index=False))
    df.to_csv("coverage.csv", index=False, mode="x")


def paired(folder, source):
    with np.load(folder / "paired.npz") as a:
        test = source["test"]
        for k in ["ids", "tpi"]:
            np.testing.assert_array_equal(a[k], source[k][test])
        np.testing.assert_array_equal(a["ending_utc"], source["ending_utc"])
        for k in ["gp", "hybrid", "obs"]:
            np.testing.assert_array_equal(a[k], source[k][:, test])
        maes = {
            k: np.nanmean(abs(a[k] - a["obs"]), 0)
            for k in ["mlwind", "hicar", "rea", "gp", "blend", "point_blend", "hybrid"]
        }
        for name, values in maes.items():
            if name != "hybrid":
                result = spatial_difference(
                    a["e"], a["n"], np.zeros(test.sum()), maes["hybrid"], values
                )
                print(source["date"], "hybrid minus", name, result)


if __name__ == "__main__":
    folder, x, y, *jobs = map(Path, sys.argv[1:])
    if len(jobs) not in [0, 4]:
        raise ValueError("supply both wind samples and both daily score folders")
    left = read(folder, x, jobs[0] if jobs else None)
    right = read(folder, y, jobs[1] if jobs else None)
    if jobs:
        paired(jobs[2], left)
        paired(jobs[3], right)
    compare(left, right)
