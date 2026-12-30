"""Conservative observation support for archive design, excluding ML test IDs."""

from pathlib import Path
import argparse

import numpy as np
import pandas as pd


def audit(corrected, installations, split):
    with np.load(split) as a:
        withheld = set(a["ids"])
    f = pd.read_csv(corrected, index_col=0)
    if not f.pop("param_short").eq("fkl010h0").all():
        raise ValueError("expected hourly mean wind")
    f.index = pd.to_datetime(f.pop("datetime").astype(str), format="%Y%m%d%H%M")
    hours = pd.date_range("2005-01-01 01:00", "2025-01-01", freq="h")
    if not f.index.is_unique or not hours.isin(f.index).all():
        raise ValueError("duplicate or missing hours")
    f = f.loc[hours, f.columns.difference(withheld)]
    good = (f > 0) & (f <= 75)
    meta = pd.read_csv(installations)
    # Omit change dates. Date-only metadata cannot resolve moves within a day.
    days = hours.normalize()
    valid = pd.DataFrame(False, index=hours, columns=f.columns)
    for r in meta[meta.smn].itertuples():
        if (
            r.nat_abbr not in f
            or not 6 <= r.height_ag <= 15
            or not np.isfinite([r.latitude, r.longitude, r.station_height]).all()
        ):
            continue
        inside = days > pd.Timestamp(r.since_date)
        if pd.notna(r.till_date):
            inside &= days < pd.Timestamp(r.till_date)
        valid.loc[inside, r.nat_abbr] = True
    kept = good & valid
    by_year = (hours - pd.Timedelta(hours=1)).year
    table = pd.DataFrame({"raw": f.notna().sum(1), "screened": kept.sum(1)})
    print(table.groupby(by_year).agg(["min", "mean"]).round(2).to_string())
    common = kept.groupby(by_year).mean().min() > 0.9
    print("above 90% every year", common.sum(), "hourly minimum", kept.loc[:, common].sum(1).min())
    return table


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ["corrected", "installations", "split"]:
        p.add_argument(k, type=Path)
    audit(**vars(p.parse_args()))
