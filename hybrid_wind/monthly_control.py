"""Check the actual 24-day design against known station series before national scoring."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .monthly_estimates import corrected_mse, estimate
from .season_budget import calendar_mask, components, read
from .season_sample import MONTHLY
from .verification_plan import annual_sets


def check(root, year):
    tag = "development" if year == 2020 else "transfer"
    data = read(root / f"corridor-{tag}-8893511/predictions-{year}.npz", PREDICTIONS[year])
    ends, good = calendar_mask(data, year)
    keep = annual_sets(ends, good)[1]
    use = np.isin(ends, data["ending"])
    # The 2020 station series skips 29 February entirely. Use the 365 represented
    # days as the sampling frame and preserve the two absent year-end intervals.
    full = use.reshape(-1, 24).any(1).repeat(24)
    times = ends[full]
    starts = (times - np.timedelta64(1, "h")).astype("datetime64[D]")
    if len(times) != 8760:
        raise ValueError("unexpected day population")
    dates = np.asarray([str(year) + day[4:] for day in sorted(MONTHLY)], dtype="datetime64[D]")
    ix = np.flatnonzero(np.isin(starts, dates))
    np.testing.assert_array_equal(starts[ix[::24]], dates)
    sizes = np.unique(starts[::24].astype("datetime64[M]"), return_counts=True)[1]

    def align(k):
        values = np.full((len(times), keep.sum()), np.nan)
        values[use[full]] = data[k][:, keep]
        return values

    y, aux = align("obs"), align("blend")
    n = np.isfinite(y).sum(0)
    rows = []
    for k in ("directional", "mlwind", "hicar"):
        if k not in data:
            continue
        target = align(k)
        known = {key: v.sum(0) / n for key, v in components(y, target).items()}
        result, se, _ = estimate(y, aux, ix, target[ix], sizes)
        bias = known["bias"]
        err = result["bias"] - bias
        rows.append(
            dict(
                year=year,
                target=k,
                sites=len(n),
                n=n.sum(),
                sample_n=np.isfinite(y[ix]).sum(),
                station_mae=abs(err).mean(),
                max_error=abs(err).max(),
                station_rmse=np.sqrt((err**2).mean()),
                rms_se=np.sqrt((se["bias"] ** 2).mean()),
                mae_known=abs(bias).mean(),
                mae_estimated=abs(result["bias"]).mean(),
                hourly_mae_change=(result["hourly_mae"] - known["hourly_mae"]).mean(),
                mse_known=(bias**2).mean(),
                mse_estimated=corrected_mse(result["bias"], se["bias"]),
            )
        )
    return rows


if __name__ == "__main__":
    out = pd.DataFrame([r for year in (2019, 2020, 2023) for r in check(Path(sys.argv[1]), year)])
    out.to_csv("control.csv", index=False, mode="x")
    print(out.round(4).to_string(index=False))
