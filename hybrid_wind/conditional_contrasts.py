"""Paired point comparisons with full-network MLWind and station REA-L."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .annual import paired_changes
from .conditional_grid import TRANSFER
from .conditional_transfer import CASES
from .daily import sealed
from .dense_score import speed_metrics
from .produce import digest
from .reference_scores import calendar_days, checked, point_methods

TRIALS = {
    2019: "9bf8d1ce3c8999a7fcab640cfbee3da41e0399f798bbeb68692a511c0f3ef362",
    2023: "8d356122854ac05ece3f712f62e410d8660c564fa15b45b2492566fe15c1639f",
}


def station_errors(obs, values):
    """Split site MSE into squared annual bias and residual variance on paired hours."""
    valid = np.isfinite(obs)
    if (
        not valid.any(0).all()
        or len(values) != 4
        or any(x.shape != obs.shape or not np.isfinite(x[valid]).all() for x in values)
    ):
        raise ValueError("missing comparison")
    mid, lo, hi, _ = values
    if np.any(lo[valid] > hi[valid]):
        raise ValueError("invalid bounds")
    err = np.where(valid, mid - obs, np.nan)
    return dict(
        n=valid.sum(0),
        bias=np.nanmean(err, 0),
        residual_var=np.nanvar(err, 0),
        mse=np.nanmean(err**2, 0),
        mae=np.nanmean(abs(err), 0),
        coverage=((obs >= lo) & (obs <= hi) & valid).sum(0) / valid.sum(0),
        below=(obs < lo).sum(0) / valid.sum(0),
        above=(obs > hi).sum(0) / valid.sum(0),
    )


def run(h, year):
    inputs, source, sha, *_ = CASES[year]
    path = h / "conditional-transfer-97117fd" / str(year) / "conditional.npz"
    if (
        digest(sealed(h / source, "sample")) != sha
        or not path.with_suffix(".npz.ready").is_file()
        or digest(path) != TRIALS[year]
    ):
        raise ValueError("wrong point sample")
    d, plan, good = checked(h.parent, h / inputs / "inputs.npz", h / source, "year", year)
    with np.load(path) as trial, np.load(plan) as p:
        if trial["source"] != sha or trial["table_sha"] != TRANSFER:
            raise ValueError("wrong calibration")
        for k in ("ids", "ending_utc"):
            np.testing.assert_array_equal(trial[k], d[k])
        values = np.moveaxis(trial["values"], -1, 0)
        subsets = {
            "all": good.any(0),
            "monthly90": p["balanced"],
            "ground": p["ground"],
            "smn": p["smn"],
            "partners": ~p["smn"],
            "high": d["tpi"] > 50,
            "valley": d["tpi"] < -50,
        }
    y = np.where(good, d["obs"].astype(float), np.nan)
    records = pd.DataFrame(dict(site=d["ids"], **subsets, **station_errors(y, values)))
    np.testing.assert_allclose(records.mse, records.bias**2 + records.residual_var)
    records.to_csv(f"sites-{year}.csv", index=False, mode="x")
    refs = point_methods(d)
    trial = values[0]
    rows, changes = [], []
    for key in ["conditional", "mlwind", "mlwind_blend", "station_rea", "dated_blend"]:
        pred = trial if key == "conditional" else refs[key]
        for group, ix in subsets.items():
            metrics = speed_metrics(y[:, ix], pred[:, ix])
            rows.append(dict(year=year, group=group, method=key, sites=ix.sum(), **metrics))
        if key != "conditional":
            changes.append(
                paired_changes(
                    calendar_days(y, year),
                    calendar_days(trial, year),
                    calendar_days(pred, year),
                    d["e"],
                    d["n"],
                    seed=year,
                ).assign(year=year, control=key)
            )
    df = pd.DataFrame(rows)
    df.to_csv(f"groups-{year}.csv", index=False, mode="x")
    ci = pd.concat(changes)
    ci.to_csv(f"paired-{year}.csv", index=False, mode="x")
    print(df[df.group.isin(["all", "ground"])].round(4).to_string(index=False))
    print(
        ci[["year", "control", "metric", "better", "change", "low", "high"]]
        .round(5)
        .to_string(index=False)
    )
    for group, ix in subsets.items():
        a = records[ix]
        print(
            year,
            group,
            "coverage min/median/max, below/above, fraction MSE from bias",
            np.round(
                [
                    a.coverage.min(),
                    a.coverage.median(),
                    a.coverage.max(),
                    a.below.mean(),
                    a.above.mean(),
                    (a.bias**2).mean() / a.mse.mean(),
                ],
                4,
            ),
        )


if __name__ == "__main__":
    for year in CASES:
        run(Path(sys.argv[1]), year)
