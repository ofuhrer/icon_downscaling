"""Sensitivity of annual grid estimates to day selection and the point control."""

from itertools import product
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .monthly_estimates import align_points, compare, estimate
from .season_budget import expand, read
from .season_sample import MONTHLY, REPLICATION
from .verification_plan import annual_sets

SHA = "6b6e32eadb0fbfa8a235de947067181d9e8af2dcf1fba68150bf649affef12b9"


def half_samples(centre, daily, sizes):
    """Every one-day-per-stratum subset. Use the same draw at all sites."""
    if (
        centre.ndim != 1
        or daily.shape != (2 * len(sizes), len(centre))
        or not 1 <= len(sizes) <= 12
        or not np.isfinite(centre).all()
    ):
        raise ValueError("invalid monthly contributions")
    expand(daily, sizes)
    signs = np.array(list(product((-1, 1), repeat=len(sizes))))
    delta = (daily[::2] - daily[1::2]) * sizes[:, None] / 2
    out = centre + signs @ delta
    np.testing.assert_allclose(out.mean(0), centre, atol=1e-10, rtol=0)
    return out


def run(h, sample, replica_sha=None):
    year = 2023 if replica_sha else 2019
    p = read(h / f"corridor-transfer-8893511/predictions-{year}.npz", PREDICTIONS[year])
    s = read(sample, replica_sha or SHA)
    summary, sites = compare(p, s, REPLICATION if replica_sha else MONTHLY)
    p = align_points(p, year)
    reference = sites[sites.method == "projected"]
    keep = annual_sets(p["ending"], np.isfinite(p["obs"]))[1]
    np.testing.assert_array_equal(reference.station, p["ids"][keep])
    ix = np.searchsorted(p["ending"], s["ending"])
    sizes = np.unique(
        (p["ending"][::24] - np.timedelta64(1, "h")).astype("datetime64[M]"), return_counts=True
    )[1]
    obs = p["obs"][:, keep].astype(float)
    ml = summary[(summary.method == "mlwind") & (summary.group == "all")].iloc[0]
    rows = []
    for proxy in ("blend", "directional", "mlwind"):
        values, se, changes = estimate(
            obs, p[proxy][:, keep], ix, s["projected"][:, keep, 0], sizes
        )
        if proxy == "blend":
            for k in ("bias", "hourly_mae"):
                np.testing.assert_array_equal(values[k], reference[k])
                np.testing.assert_array_equal(se[k], reference[k + "_se"])
        for k, control in (("bias", ml.mae_of_means), ("hourly_mae", ml.hourly_mae)):
            draws = half_samples(values[k], changes[k], sizes)
            loss = abs(draws).mean(1) if k == "bias" else draws.mean(1)
            lo, mid, hi = np.quantile(loss, [0.025, 0.5, 0.975])
            rows.append(
                dict(
                    proxy=proxy,
                    metric="mae_of_means" if k == "bias" else k,
                    full_draw=np.mean(abs(values[k])) if k == "bias" else np.mean(values[k]),
                    mlwind=control,
                    subsets=len(draws),
                    better=(loss < control).sum(),
                    low=lo,
                    median=mid,
                    high=hi,
                    site_se_median=np.median(se[k]),
                    site_se_max=se[k].max(),
                )
            )
    df = pd.DataFrame(rows)
    df.to_csv("sensitivity.csv", index=False)
    print(df.round(5).to_string(index=False))
    print("matched hours", reference.n.sum())
    print(
        reference.loc[
            reference.bias.abs().nlargest(5).index,
            ["station", "observed", "speed", "bias", "bias_se"],
        ]
        .round(4)
        .to_string(index=False)
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:])
