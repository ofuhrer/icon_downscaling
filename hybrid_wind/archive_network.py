"""Use one dated SwissMetNet conditioning rule throughout the 20-year archive."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .early_network import masks
from .first_day import sector
from .replay import save


def inventory(root):
    src = root / "hybrid"
    file = next(src.glob("smn_corrected*010h0*.csv"))
    c = np.load(root / "sek2020/annual-context.npz")
    n = len(c["context"])
    if n != 685 or set(c["context"]) & set(c["ids"]):
        raise ValueError("unexpected split")
    ids = np.intersect1d(c["context"], pd.read_csv(file, nrows=0).columns.to_numpy(dtype=str))
    obs = pd.read_csv(file, usecols=["datetime", "param_short", *ids])
    if not obs.pop("param_short").eq("fkl010h0").all():
        raise ValueError("unexpected variable")
    obs.index = pd.to_datetime(obs.pop("datetime").astype(str), format="%Y%m%d%H%M")
    hours = pd.date_range("2005-01-01 01:00", "2025-01-01 00:00", freq="h")
    if not obs.index.is_unique or not hours.isin(obs.index).all() or len(hours) != 175320:
        raise ValueError("time coverage")
    with np.load(root / "gg22/context.npz") as ctx:
        pos = pd.DataFrame(dict(x=ctx["x"], y=ctx["y"]), index=ctx["ids"])
    obs = obs.loc[hours, ids]
    active = masks(hours, obs, pd.read_csv(src / "installations.csv"), pos.loc[ids])
    keep = active.any(0)
    ids, active = ids[keep], active[:, keep]
    ix = [list(c["context"]).index(i) for i in ids]
    angles = sector(c)[:, ix]
    sx = c["NWP_SX_500M_10M"][:, ix]
    available = np.zeros((len(ids), 72), bool)
    for j, d in np.ndindex(available.shape):
        v = sx[angles[:, j] == d, j]
        available[j, d] = len(v) > 0 and np.ptp(v) <= 1e-5
    valid = available.all(1)
    print(
        "sites",
        len(ids),
        "incomplete directional tables",
        list(ids[~valid]),
        "lost reports",
        active[:, ~valid].sum(),
    )
    ids, active = ids[valid], active[:, valid]
    with np.load(src / "earlymask-9c923dd/early-mask.npz") as early:
        idx = np.flatnonzero(active[:43823].any(0))
        np.testing.assert_array_equal(ids[idx], early["context"])
        np.testing.assert_array_equal(active[:43823, idx], early["active"])
        np.testing.assert_array_equal(hours[:43823].to_numpy(), early["ending"])
    epoch = hours - pd.Timedelta(hours=1)
    if (active.sum(1) == 0).any():
        raise ValueError("empty network")
    annual = []
    for year in range(2005, 2025):
        a = active[epoch.year == year]
        annual.append(a.mean(0))
        print(
            year,
            len(a),
            "sites min mean max",
            a.any(0).sum(),
            a.sum(1).min(),
            a.sum(1).mean().round(2),
            a.sum(1).max(),
        )
    core = np.min(annual, axis=0) >= 0.90
    count = active[:, core].sum(1)
    print("all years >=90%", core.sum(), "minimum", count.min(), "empty hours", (count == 0).sum())
    print("2010 boundary", active[43822:43825].sum(1))
    save(
        Path("archive-mask.npz"),
        context=ids,
        active=active,
        ending=hours.to_numpy(dtype="datetime64[s]"),
        core=core,
    )
    year = epoch.year == 2020
    y = obs.loc[year, ids].to_numpy(dtype="f4")
    y[~active[year]] = np.nan
    ix = [list(c["context"]).index(i) for i in ids]
    z = c["y"][:, ix]
    both = np.isfinite(y) & np.isfinite(z)
    print(
        "2020, screened, matched, mean/max difference",
        np.isfinite(y).sum(),
        both.sum(),
        np.mean(abs(y[both] - z[both])),
        np.max(abs(y[both] - z[both])),
    )
    save(
        Path("context-2020.npz"),
        context=ids,
        ending=hours[year].to_numpy(dtype="datetime64[s]"),
        y=y,
        core=core,
    )


if __name__ == "__main__":
    inventory(Path(sys.argv[1]))
