"""Compare station bias and changes of mean wind between the two reserved years."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .network_spread import terrain
from .reference_scores import checked, point_methods
from .verification_plan import annual_sets


def common(first, second, a, b):
    # Align by UTC start month, day and hour. Do not compress observation gaps.
    for x, y, year, n in [(first, a, 2019, 8760), (second, b, 2023, 8758)]:
        np.testing.assert_array_equal(
            x["ending_utc"], np.datetime64(f"{year}-01-01T01") + np.arange(n)
        )
        if y.dtype != bool or y.shape != (n, len(x["ids"])):
            raise ValueError("wrong reporting mask")
    for k in ("ids", "e", "n", "tpi", "excluded", "model_sha"):
        np.testing.assert_array_equal(first[k], second[k])
    mask = a.copy()
    mask[-2:] = False
    mask[:-2] &= b
    _, keep, _ = annual_sets(first["ending_utc"], mask)
    return mask[:-2], keep


def means(x, mask):
    """Each comparison uses exactly the same hours at each site."""
    values = {**point_methods(x), "obs": x["obs"]}
    result = {}
    for k, data in values.items():
        a = data[: len(mask)]
        if not mask.any(axis=0).all() or not np.isfinite(a[mask]).all():
            raise ValueError("missing data in a matched pair")
        result[k] = np.nanmean(np.where(mask, a, np.nan), axis=0, dtype=float)
    return result


def run(h, replica):
    first, _, a = checked(
        h.parent, h / "point-reference-db4cad5/inputs.npz", h / "point_year-6033949", "year"
    )
    second, _, b = checked(h.parent, h / "replica-input-1cd662c/inputs.npz", replica, "year", 2023)
    mask, keep = common(first, second, a, b)
    old, new = [means(x, mask) for x in (first, second)]
    obs = new["obs"] - old["obs"]
    group = terrain(first["tpi"])
    sites = pd.DataFrame(dict(site=first["ids"], hours=mask.sum(0), monthly90=keep, group=group))
    for k in old:
        sites[k + "_2019"] = old[k]
        sites[k + "_2023"] = new[k]
    sites.to_csv("matched_means.csv", mode="x", index=False)
    rows = []
    for label, use in [
        ("monthly90", keep),
        ("high", keep & (group == 1)),
        ("valley", keep & (group == 2)),
        ("all", np.ones_like(keep)),
    ]:
        if not use.any():
            continue
        for k in ("station_rea", "mlwind", "dated", "dated_blend", "buffered_blend"):
            error = [(year[k] - year["obs"])[use] for year in (old, new)]
            delta = (new[k] - old[k])[use]
            actual = obs[use]
            rows.append(
                dict(
                    group=label,
                    method=k,
                    sites=use.sum(),
                    hours=mask[:, use].sum(),
                    same_bias=(error[0] * error[1] > 0).sum(),
                    bias_r=np.corrcoef(*error)[0, 1] if use.sum() > 2 else np.nan,
                    obs_change=actual.mean(),
                    model_change=delta.mean(),
                    no_change_mae=abs(actual).mean(),
                    change_mae=abs(delta - actual).mean(),
                    improved=(abs(delta - actual) < abs(actual)).sum(),
                )
            )
    summary = pd.DataFrame(rows)
    summary.to_csv("contrasts.csv", mode="x", index=False)
    print(summary.round(4).to_string(index=False))


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
