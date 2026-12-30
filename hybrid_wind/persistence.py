"""Check whether point errors recur at the same sites on matched UTC calendars."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .exceedance import point_fields, probability
from .holdout import MODEL
from .network_spread import terrain
from .portable import Frozen
from .produce import digest


def support(a, b, rows_a, rows_b):
    """Intersect masks by start month, day and hour, omitting 29 February."""
    days = np.arange("2019-01-01", "2020-01-01", dtype="datetime64[h]")
    if a.shape != b.shape or a.ndim != 2 or len(a) != len(days):
        raise ValueError("expected two non-leap hourly arrays")
    month = days.astype("datetime64[M]").astype(int) % 12
    np.testing.assert_array_equal(rows_a, np.arange(len(days)))
    np.testing.assert_array_equal(rows_b, rows_a + 24 * (month >= 2))
    ok = np.isfinite(a) & np.isfinite(b)
    complete = np.all([ok[month == i].mean(axis=0) >= 0.9 for i in range(12)], axis=0)
    return ok, complete


def run(h):
    path = h / "portable-be2fa5e/frozen.npz"
    if digest(path) != MODEL:
        raise ValueError("wrong model")
    gp = Frozen(path)
    fields = [point_fields(h, gp, year) for year in (2019, 2020)]
    a, b = fields
    ids, e, n, rows, _ = a[-1]
    other_ids, east, north, other_rows, _ = b[-1]
    np.testing.assert_array_equal(ids, other_ids)
    np.testing.assert_array_equal(a[1], b[1])
    if len(np.unique(ids)) != len(ids) or not (np.hypot(e - east, n - north) < 50).all():
        raise ValueError("station or coordinate mismatch")
    ok, keep = support(a[0], b[0], rows, other_rows)
    data = pd.DataFrame(dict(site=ids, group=terrain(a[1]), pairs=ok.sum(axis=0), complete=keep))
    for obs, _, speed, mu, sd, raw, meta in fields:
        blend = 0.75 * speed + 0.25 * raw
        p = probability(gp, mu, sd, 8.0 + speed - blend)
        for key, values in {
            "blend": blend - obs,
            "raw": raw - obs,
            "gp": speed - obs,
            "probability_pp": 100 * (p - (obs > 8)),
        }.items():
            if not np.isfinite(values[ok]).all():
                raise ValueError("nonfinite prediction")
            data[f"{key}_{meta[-1]}"] = np.nanmean(np.where(ok, values, np.nan), axis=0)
    data.to_csv("bias.csv", mode="x", index=False)
    for sub in [data[keep], data[keep & (ids != "CHA")], data]:
        print(len(sub), "sites", sub.pairs.sum(), "pairs", sub.groupby("group").size().to_dict())
        for key in ["blend", "raw", "gp", "probability_pp"]:
            x = sub[[f"{key}_2019", f"{key}_2020"]]
            centred = x - x.groupby(sub.group).transform("mean")
            print(
                key,
                "same sign",
                int((x.prod(axis=1) > 0).sum()),
                "r, rank r, within-class r",
                np.round(
                    [x.corr().iloc[0, 1], x.corr("spearman").iloc[0, 1], centred.corr().iloc[0, 1]],
                    3,
                ),
            )


if __name__ == "__main__":
    run(Path(sys.argv[1]))
