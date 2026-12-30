"""Audit the availability of the 41 partner calibrators without reading reserved outcomes."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd


def inventory(root, cal):
    src = root / "hybrid"
    with (
        np.load(cal / "locations.npz") as loc,
        np.load(src / "splits-6033272/availability.npz") as a,
    ):
        ids = loc["ids"][~loc["test"]]
        ix = [list(a["ids"]).index(k) for k in ids]
        meta = (
            pd.read_csv(src / "stations_metadata.csv")
            .set_index("station", verify_integrity=True)
            .loc[ids]
        )
        m = (
            pd.read_csv(src / "installations.csv")
            .set_index("installation_id")
            .loc[meta.installation_id]
        )
        np.testing.assert_array_equal(m.nat_abbr, ids)
        if not m.spn.all() or m.smn.any() or len(ids) != 41:
            raise ValueError("calibration partition")
        times = np.datetime64("2020-01-01T00") + a["times"].astype("timedelta64[h]")
        days = times.astype("datetime64[D]")[:, None]
        active = (days > m.since_date.to_numpy(dtype="datetime64[D]")) & (
            days < m.till_date.fillna("2100-01-01").to_numpy(dtype="datetime64[D]")
        )
        valid = a["finite"][:, ix] & active
        expected = pd.date_range("2005-01-01 01:00", "2025-01-01 00:00", freq="h")
        count = pd.Series(valid.sum(1), index=pd.to_datetime(times)).reindex(expected)
        if len(count) != 175320 or count.isna().sum() != 43823:
            raise ValueError("archive time axis")
        for date in ["2020-02-11", "2020-07-15"]:
            with np.load(cal / (date + ".npz")) as p:
                np.testing.assert_array_equal(
                    count.loc[pd.to_datetime(p["ending_utc"])],
                    np.isfinite(p["obs"][:, ~loc["test"]]).sum(1),
                )
        print(
            "missing archived timestamps",
            count.isna().sum(),
            "available below 10/20/30 sites",
            [(count < k).sum() for k in (10, 20, 30)],
        )
        for y, series in count.dropna().groupby(
            (count.dropna().index - pd.Timedelta(hours=1)).year
        ):
            print(y, len(series), int(series.min()), round(series.mean(), 2), int(series.max()))


if __name__ == "__main__":
    inventory(*map(Path, sys.argv[1:]))
