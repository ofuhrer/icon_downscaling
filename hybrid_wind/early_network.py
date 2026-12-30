"""Audit the pilot network rule for every missing predictor hour before 2010."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist

from .first_day import sector
from .replay import save


def masks(hours, obs, installs, xy):
    """Use dated mast positions to screen the fixed GP station predictors."""
    if not xy.index.is_unique or not np.isfinite(xy.to_numpy()).all():
        raise ValueError("invalid GP coordinates")
    days = hours.normalize()
    active = np.zeros(obs.shape, dtype=bool)
    for row in installs.itertuples():
        if row.nat_abbr not in obs.columns or not row.smn or not 6 <= row.height_ag <= 15:
            continue
        dx, dy = xy.loc[row.nat_abbr].to_numpy() - [row.e_coord, row.n_coord]
        if not np.hypot(dx, dy) < 50:
            continue
        valid = days > pd.Timestamp(row.since_date)
        if pd.notna(row.till_date):
            valid &= days < pd.Timestamp(row.till_date)
        j = obs.columns.get_loc(row.nat_abbr)
        if active[valid, j].any():
            raise ValueError("overlapping qualifying installations")
        active[valid, j] = True
    return active & (obs.to_numpy() > 0) & (obs.to_numpy() <= 75)


def summarise(title, mask, dist):
    count = mask.sum(1)
    if count.min() < 1:
        raise ValueError("no conditioning stations")
    # Group repeated observation patterns to bound memory.
    unique, inverse = np.unique(mask, axis=0, return_inverse=True)
    nearest = np.stack([dist[:, row].min(axis=1) for row in unique])[inverse.reshape(-1)]
    print(
        title,
        len(count),
        "reporting min/mean/max",
        count.min(),
        round(count.mean(), 2),
        count.max(),
        "nearest km p50/95/max",
        np.round(np.percentile(nearest, [50, 95, 100]) / 1000, 2),
        "fraction >50 km",
        round((nearest > 50000).mean(), 4),
    )


def run(root):
    src = root / "hybrid"
    raw = pd.read_csv(next(src.glob("smn_corrected*010h0*.csv")), nrows=43825, index_col=0)
    if not raw.pop("param_short").eq("fkl010h0").all():
        raise ValueError("wrong variable")
    raw.index = pd.to_datetime(raw.pop("datetime").astype(str), format="%Y%m%d%H%M")
    hours = pd.date_range("2005-01-01 01:00", "2010-01-01 00:00", freq="h")
    if not raw.index.is_unique or not hours.isin(raw.index).all() or len(hours) != 43824:
        raise ValueError("missing or duplicated timestamps")
    inv = np.load(src / "splits-6033272/availability.npz")
    c = np.load(root / "sek2020/annual-context.npz")
    n = len(c["context"])
    np.testing.assert_array_equal(c["context"], inv["ids"][:n])
    if set(c["context"]) & set(c["ids"]) or len(inv["ids"]) - n != 48:
        raise ValueError("wrong split")
    ctx = np.load(root / "gg22/context.npz")
    pos = pd.DataFrame(dict(x=ctx["x"], y=ctx["y"]), index=ctx["ids"])
    ids = np.intersect1d(c["context"], raw.columns.to_numpy(dtype=str))
    active = masks(hours, raw.loc[hours, ids], pd.read_csv(src / "installations.csv"), pos.loc[ids])
    keep = active.any(0)
    ids, active = ids[keep], active[:, keep]
    metadata = (
        pd.read_csv(src / "stations_metadata.csv").set_index("station").loc[inv["ids"], ["x", "y"]]
    )
    distances = cdist(metadata.iloc[n:], pos.loc[ids])
    for year in range(2005, 2010):
        rows = (hours[:-1] - pd.Timedelta(hours=1)).year == year
        summarise(year, active[:-1][rows], distances)
    summarise("all missing", active[:-1], distances)
    cols = np.array([list(c["context"]).index(k) for k in ids])
    az = sector(c)[:, cols]
    sx = c["NWP_SX_500M_10M"][:, cols]
    known = np.zeros((len(cols), 72), bool)
    for j in range(len(cols)):
        for a in range(72):
            v = sx[az[:, j] == a, j]
            known[j, a] = len(v) > 0 and np.ptp(v) <= 1e-5
    print(
        "sites",
        len(ids),
        "incomplete sector tables",
        sum(~known.all(axis=1)),
        "missing sectors",
        (~known).sum(),
    )
    epoch = np.datetime64("2020-01-01T00")
    first = epoch + np.timedelta64(int(inv["times"][0]), "h")
    if first != hours[-1].to_datetime64():
        raise ValueError("unexpected boundary")
    new = inv["finite"][0, :n]
    print(
        "at transition historical/archived/common",
        active[-1].sum(),
        new.sum(),
        (active[-1] & new[cols]).sum(),
    )
    summarise("first archived", new[None], cdist(metadata.iloc[n:], metadata.iloc[:n]))
    save(
        Path("early-mask.npz"),
        ending=hours[:-1].to_numpy(dtype="datetime64[s]"),
        context=ids,
        active=active[:-1],
        known=known,
        transition=active[-1],
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]))
