"""Annual changes over common observed hours for alternative station histories."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd
from .annual import paired_changes
from .conditional_transfer import CASES
from .paired_years import common
from .produce import digest
from .reference_scores import checked

OUTPUTS = {
    2019: "a5b6df19a9b7133a27ef970e9246f3c5c92d5005ebed284db734856b7818aa08",
    2023: "f11153aff995d1efdd1317289aa74afd5c1c2a449d599e35a3f496599df46f49",
}


def read(h, year):
    source, reference, sha, *_ = CASES[year]
    point, _, good = checked(h.parent, h / source / "inputs.npz", h / reference, "year", year)
    path = h / f"network-calibration-d958877/{year}.npz"
    if digest(path) != OUTPUTS[year] or digest(h / reference / "sample.npz") != sha:
        raise ValueError("changed scores")
    with np.load(path) as a:
        np.testing.assert_array_equal(point["ids"], a["ids"])
        np.testing.assert_array_equal(point["ending_utc"], a["ending"])
        np.testing.assert_array_equal(point["mlwind"], a["mlwind"])
        return point, good, dict(a)


def run(h):
    old, a, x = read(h, 2019)
    new, b, y = read(h, 2023)
    mask, keep = common(old, new, a, b)
    full = np.vstack([mask, np.zeros((2, len(keep)), bool)])

    def delta(one, two):
        d = two.astype(float) - one[: len(mask)].astype(float)
        if not np.isfinite(d[mask]).all():
            raise ValueError("missing matched hours")
        out = np.full(full.shape, np.nan)
        out[:-2] = np.where(mask, d, np.nan)
        return out

    truth = delta(old["obs"], new["obs"])
    experiments = {
        "dated": ("dated", "dated"),
        "expansion": ("early", "dated"),
        "adjusted": ("early_scaled", "dated"),
        "fixed": ("fixed", "fixed"),
        "scaled_fixed": ("fixed_scaled", "fixed_scaled"),
        "mlwind": ("mlwind", "mlwind"),
        "blend": ("blend", "blend"),
        "rea": ("rea", "rea"),
    }
    shifts = {key: delta(x[i], y[j]) for key, (i, j) in experiments.items()}
    shifts["zero"] = np.zeros_like(truth)
    observed = np.nanmean(truth, 0)
    results = pd.DataFrame(dict(site=old["ids"], hours=mask.sum(0), monthly90=keep, obs=observed))
    scores = []
    for key, v in shifts.items():
        change = np.nanmean(v, 0)
        results[key] = change
        for group, use in (
            ("monthly90", keep),
            ("all", np.ones_like(keep)),
            ("omit_ricken", old["ids"] != "MMRIC"),
        ):
            contrasts = {}
            for baseline in ("dated", "expansion"):
                stats = paired_changes(
                    truth[:, use],
                    v[:, use],
                    shifts[baseline][:, use],
                    old["e"][use],
                    old["n"][use],
                    seed=2023,
                )
                row = stats.set_index("metric").loc["annual_mean_mae"]
                contrasts.update(
                    {baseline + "_" + k: row[k] for k in ("better", "change", "low", "high")}
                )
            scores.append(
                dict(
                    method=key,
                    group=group,
                    sites=use.sum(),
                    pairs=mask[:, use].sum(),
                    mae=abs(change - observed)[use].mean(),
                    bias=(change - observed)[use].mean(),
                    positive_skill=(abs(change - observed)[use] < abs(observed[use])).sum(),
                    **contrasts,
                )
            )
    results.to_csv("stations.csv", mode="x", index=False)
    pd.DataFrame(scores).to_csv("changes.csv", mode="x", index=False)
    print(pd.DataFrame(scores).round(4).to_string(index=False))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
