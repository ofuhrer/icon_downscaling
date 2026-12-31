"""Check the two-day sampling estimator against continuous, fully audited winter windows."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .monthly_estimates import estimate as two_day
from .season_budget import read
from .season_sample import JANUARY, MONTHLY, WINTER_WINDOWS
from .season_sampling import estimate
from .terrain_support import SAMPLES
from .valley_ceiling import TEN
from .verification_plan import annual_sets


def exhaustive(obs, target, proxy):
    """Use each possible pair of days once, with the same dates at every site."""
    if obs.ndim != 2 or len(obs) % 24 or len(obs) < 48:
        raise ValueError("expected at least two whole days")
    n = len(obs) // 24
    a, b = np.triu_indices(n, k=1)
    w = np.zeros((len(a), n))
    w[np.arange(len(a)), a] = n / 2
    w[np.arange(len(b)), b] = n / 2
    estimates = estimate(obs, target, w, proxy)
    exact = estimate(obs, target, np.ones((1, n)))
    for t, x in zip(exact, estimates, strict=True):
        np.testing.assert_allclose(x.mean(axis=0), t[0], rtol=0, atol=1e-10)
    return a, b, exact, estimates


def check_sample(h, sample, mode):
    days = JANUARY[:10] if mode == "ten" else WINTER_WINDOWS[mode]
    n = len(days) * 24
    year = read(h / "corridor-transfer-8893511/predictions-2019.npz", PREDICTIONS[2019])
    expected = np.datetime64("2019-01-01T00") + np.arange(1, n + 1).astype("timedelta64[h]")
    np.testing.assert_array_equal(sample["ending"], expected)
    np.testing.assert_array_equal(year["ending"][:n], expected)
    np.testing.assert_array_equal(sample["ids"], year["ids"])
    for key, ref in [("obs", "obs"), ("directional_point", "directional"), ("mlwind", "mlwind")]:
        np.testing.assert_array_equal(sample[key], year[ref][:n])
    for folder, sha in (TEN, SAMPLES[2019]):
        prior = read(h / folder / "sample.npz", sha)
        mask = prior["ending"] <= expected[-1]
        ix = np.searchsorted(expected, prior["ending"][mask])
        if set(prior) != set(sample):
            raise ValueError("inconsistent sample fields")
        for k in prior:
            if k == "ids":
                np.testing.assert_array_equal(prior[k], sample[k])
            else:
                np.testing.assert_array_equal(prior[k][mask], sample[k][ix])
    balanced = annual_sets(year["ending"], np.isfinite(year["obs"]))[1]
    if balanced.sum() != 31:
        raise ValueError("changed annual population")
    return year["blend"][:n], balanced


def run(h, path, sha, mode):
    sample = read(path, sha)
    blend, keep = check_sample(h, sample, mode)
    y = sample["obs"][:, keep].astype(float)
    methods = {k: sample[k][:, keep, 0] for k in ("grid_blend", "projected")}
    methods["mlwind"] = sample["mlwind"][:, keep]
    n = len(y) // 24
    draw = sorted(i for i, d in enumerate(JANUARY[:n]) if d in MONTHLY)
    records = []
    table = []
    ids = sample["ids"][keep]
    for name, target in methods.items():
        a, b, (signed, hourly), (bias, loss) = exhaustive(y, target, blend[:, keep])
        selected = np.zeros(len(a), bool)
        if len(draw) == 2:
            selected = (a == draw[0]) & (b == draw[1])
            ix = (np.array(draw)[:, None] * 24 + np.arange(24)).ravel()
            v, _, _ = two_day(y, blend[:, keep], ix, target[ix], np.array([n]))
            np.testing.assert_allclose(bias[selected][0], v["bias"], rtol=0, atol=1e-10)
            np.testing.assert_allclose(loss[selected][0], v["hourly_mae"], rtol=0, atol=1e-10)
        records.append(
            pd.DataFrame(
                dict(
                    site=ids,
                    method=name,
                    reports=np.isfinite(y).sum(0),
                    observed=np.nanmean(y, axis=0),
                    bias=signed[0],
                    hourly_mae=hourly[0],
                    bias_pair_sd=bias.std(0),
                    hourly_mae_pair_sd=loss.std(0),
                )
            )
        )
        # Point MLWind is known on the full calendar. Keep its benchmark exact.
        for metric, value, pairs in [
            ("means", abs(signed).mean(), abs(bias).mean(1)),
            ("hourly", hourly.mean(), loss.mean(1)),
        ]:
            if name == "mlwind":
                pairs = np.full(len(a), value)
            table.append(
                pd.DataFrame(
                    dict(
                        first=a + 1,
                        second=b + 1,
                        selected=selected,
                        method=name,
                        metric=metric,
                        exact=value,
                        estimate=pairs,
                    )
                )
            )
    pd.concat(records).to_csv("balanced_sites.csv", index=False, mode="x")
    results = pd.concat(table)
    results.to_csv("draws.csv", index=False, mode="x")
    rows = []
    for metric, d in results.groupby("metric"):
        t = d.pivot(index=["first", "second", "selected"], columns="method", values="estimate")
        full = d.groupby("method").exact.first()
        for control in ("grid_blend", "mlwind"):
            delta = t.projected - t[control]
            exact = full.projected - full[control]
            chosen = delta[t.index.get_level_values("selected")]
            rows.append(
                dict(
                    metric=metric,
                    control=control,
                    projected=full.projected,
                    reference=full[control],
                    difference=exact,
                    pairs=len(t),
                    opposite=(exact * delta < 0).sum(),
                    ties=(delta == 0).sum(),
                    low=delta.quantile(0.025),
                    high=delta.quantile(0.975),
                    selected=chosen.iloc[0] if len(chosen) else np.nan,
                )
            )
    summary = pd.DataFrame(rows)
    summary.to_csv("contrasts.csv", index=False, mode="x")
    print(summary.round(5).to_string(index=False))


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4])
