"""Replace sampled months in the 2019 annual error calculation with continuous verification."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .monthly_estimates import compare, estimate
from .season_budget import expand, read
from .season_sample import MONTHLY
from .terrain_support import SAMPLES
from .verification_plan import annual_sets


def prefix(year, original, complete):
    """Require a full prefix of UTC calendar months and unchanged overlapping forecasts."""
    calendar = np.arange("2019-01-01T01", "2020-01-01T01", dtype="datetime64[h]")
    np.testing.assert_array_equal(year["ending"], calendar)
    clock = complete["ending"]
    n = len(clock)
    np.testing.assert_array_equal(clock, calendar[:n])
    months = (calendar - np.timedelta64(1, "h")).astype("datetime64[M]")
    if not n or (n < len(calendar) and months[n] == months[n - 1]):
        raise ValueError("incomplete calendar month")
    ix = np.searchsorted(calendar, original["ending"])
    np.testing.assert_array_equal(calendar[ix], original["ending"])
    np.testing.assert_array_equal(year["ids"], complete["ids"])
    np.testing.assert_array_equal(year["ids"], original["ids"])
    overlap = ix < n
    for key in ("obs", "mlwind", "directional_point", "grid_blend", "projected", "lower", "upper"):
        np.testing.assert_array_equal(original[key][overlap], complete[key][ix[overlap]])
    for key, ref in [("obs", "obs"), ("mlwind", "mlwind"), ("directional_point", "directional")]:
        np.testing.assert_array_equal(year[ref][:n], complete[key])
    sizes = np.unique(months[::24], return_counts=True)[1]
    m = len(np.unique(months[:n]))
    if overlap.sum() != m * 48:
        raise ValueError("missing monthly pair")
    return ix, sizes, m


def combine(y, control, ix, sampled, continuous, sizes, m):
    """A complete month serves as its own control and contributes zero sampling variance."""
    if not 1 <= m <= len(sizes) or len(continuous) != 24 * sizes[:m].sum():
        raise ValueError("incomplete replacement")
    np.testing.assert_array_equal(sampled[: 48 * m], continuous[ix[: 48 * m]])
    proxy = np.array(control, dtype=float, copy=True)
    proxy[: len(continuous)] = continuous
    values, se, changes = estimate(y, proxy, ix, sampled, sizes)
    for k in changes:
        np.testing.assert_array_equal(changes[k][: 2 * m], 0)
    return values, se, changes


def run(h, path, sha):
    year = read(h / "corridor-transfer-8893511/predictions-2019.npz", PREDICTIONS[2019])
    folder, pin = SAMPLES[2019]
    original = read(h / folder / "sample.npz", pin)
    complete = read(path, sha)
    ix, sizes, m = prefix(year, original, complete)
    _, prior = compare(year, original, MONTHLY)
    keep = annual_sets(year["ending"], np.isfinite(year["obs"]))[1]
    obs = year["obs"][:, keep].astype(float)
    ids = year["ids"][keep]
    ml = prior[prior.method == "mlwind"]
    np.testing.assert_array_equal(ml.station, ids)
    rows = []
    sites = []
    for key in ("projected", "grid_blend"):
        old = prior[prior.method == key]
        np.testing.assert_array_equal(old.station, ids)
        target = original[key][:, keep, 0]
        known = complete[key][:, keep, 0]
        for proxy in ("blend", "directional", "mlwind"):
            control = year[proxy][:, keep]
            previous, _, _ = estimate(obs, control, ix, target, sizes)
            values, se, changes = combine(obs, control, ix, target, known, sizes, m)
            if proxy == "blend":
                for k in ("bias", "hourly_mae"):
                    np.testing.assert_array_equal(previous[k], old[k])
                sites.append(
                    pd.DataFrame(
                        dict(
                            site=ids,
                            model=key,
                            n=np.isfinite(obs).sum(0),
                            observed=np.nanmean(obs, axis=0),
                            estimate=np.nanmean(obs, axis=0) + values["bias"],
                            bias=values["bias"],
                            bias_se=se["bias"],
                            mae=values["hourly_mae"],
                            mlwind_bias=ml.bias.to_numpy(),
                        )
                    )
                )
            rows.append(
                dict(
                    model=key,
                    proxy=proxy,
                    months=m,
                    hours=len(known) + len(ix) - 48 * m,
                    sites=len(ids),
                    mae=values["hourly_mae"].mean(),
                    prior_mae=previous["hourly_mae"].mean(),
                    se=expand(changes["hourly_mae"].mean(1), sizes)[1],
                    means=abs(values["bias"]).mean(),
                    prior_means=abs(previous["bias"]).mean(),
                    mlwind_means=abs(ml.bias).mean(),
                    mlwind_mae=ml.hourly_mae.mean(),
                    better=(abs(values["bias"]) < abs(ml.bias.to_numpy())).sum(),
                    max_change=abs(values["bias"] - previous["bias"]).max(),
                )
            )
    frame = pd.DataFrame(rows)
    frame.to_csv("annual.csv", index=False, mode="x")
    pd.concat(sites).to_csv("annual_sites.csv", index=False, mode="x")
    print(frame.round(6).to_string(index=False))


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
