"""Check actual sparse inputs and score only collocated, dated SwissMetNet observations."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .daily import sealed
from .daily_product import indices
from .holdout_composition import PANEL
from .interval_transfer import evaluate
from .point_year import CALENDAR
from .produce import bounded_target, digest
from .season_budget import read
from .season_read import producer
from .season_sample import MINIMUM
from .window_plan import minimum_request


def match(panel, ends, ids, rows, cols):
    """Keep every positive corrected report. Fail if its dated mast moved to another cell."""
    if len(set(ids)) != len(ids) or len(set(panel["ids"])) != len(panel["ids"]):
        raise ValueError("duplicate station")
    t = np.searchsorted(panel["ending_utc"], ends)
    np.testing.assert_array_equal(panel["ending_utc"][t], ends)
    site = pd.Index(ids).get_indexer(panel["ids"])
    if np.any(site < 0):
        raise ValueError("incomplete station extraction")
    y = panel["speed"][t]
    good = panel["quality"][t] == 0
    np.testing.assert_array_equal(good, np.isfinite(y) & (y > 0))
    hour, mast = np.nonzero(good)
    k = panel["episode"][t[hour], mast]
    if not len(k) or np.any(k < 0):
        raise ValueError("missing installation")
    i = site[mast]
    np.testing.assert_array_equal(panel["station"][k], ids[i])
    np.testing.assert_array_equal(panel["row"][k], rows[i])
    np.testing.assert_array_equal(panel["col"][k], cols[i])
    return hour, i, k, y[hour, mast]


def extract(h, folder):
    names, [(date, sha, counts)] = minimum_request(h)
    ends = np.datetime64(date, "h") + np.arange(1, 25)
    panel = read(h / "holdout-panel-a04ade0/archive/panel.npz", PANEL)
    if panel["calendar_sha"] != CALENDAR:
        raise ValueError("wrong archive calendar")
    month = read(h / "calendar-0494f83/months" / (date[:7] + ".npz"), sha)
    src = sealed(folder, MINIMUM)
    pin = producer(MINIMUM)
    with np.load(src) as f, np.load(sealed(folder / "trace", MINIMUM)) as t:
        if (
            t["site_sha"] != digest(src)
            or f["recipe"][1] != sha
            or (f["revision"], f["manifest"]) != pin
            or f["recipe"][-1] != pin[0]
        ):
            raise ValueError("unmatched historical product")
        ids = np.array(names.split(","))
        for data in (f, t):
            np.testing.assert_array_equal(data["ending_utc"], ends)
            np.testing.assert_array_equal(data["ids"], ids)
        np.testing.assert_array_equal(f["counts"], np.array(counts.split(","), int))
        np.testing.assert_array_equal(f["excluded"], month["excluded"])
        grid = dict(
            context=month["ids"],
            x=np.arange(2474125, 2844000, 250),
            y=np.arange(1059125, 1324000, 250),
        )
        r, c = indices(grid, f)
        hour, site, k, y = match(panel, ends, ids, r, c)
        base = t["initial"][..., 0] * t["scale"]
        gp, centre = np.moveaxis(f["targets"], 1, 0)
        np.testing.assert_allclose(t["scale"], 1, atol=1e-6, rtol=0)
        np.testing.assert_allclose(t["target"], bounded_target(base, gp, centre), atol=1e-9, rtol=0)
        lo, hi = f["limits"]
        projected = f["wind"][:, 0]
        if (
            np.any((lo > projected) | (hi < projected))
            or not np.isfinite(lo + hi + projected).all()
        ):
            raise ValueError("inconsistent limits")
        sel = (hour, site)
        return pd.DataFrame(
            dict(
                station=ids[site],
                ending_utc=ends[hour],
                installation=panel["installation"][k],
                ground=panel["ground"][k],
                height=panel["height"][k],
                reports=f["counts"][hour],
                obs=y,
                rea=f["raw"][sel],
                grid_blend=(0.75 * f["gp"] + 0.25 * f["raw"])[sel],
                background=base[sel],
                adjusted=t["adjusted"][..., 0][sel],
                projected=projected[sel],
                lower=lo[sel],
                upper=hi[sel],
            )
        )


def score(d):
    y = d.obs.to_numpy()
    if not len(y) or not np.isfinite(d.loc[:, "obs":"upper"].to_numpy()).all():
        raise ValueError("missing historical data")
    return dict(
        obs=y.mean(),
        **{
            key: abs(d[key] - y).mean()
            for key in ("rea", "grid_blend", "background", "adjusted", "projected")
        },
        bias=(d.projected - y).mean(),
        **evaluate(y, d.lower.to_numpy(), d.upper.to_numpy()),
    )


def run(h, folder):
    d = extract(h, folder)
    d.to_csv("observations.csv", index=False, mode="x")
    groups = {
        "all": d,
        "10m": d[d.ground],
        "minimum": d[d.reports == d.reports.min()],
        **dict(tuple(d.groupby("station"))),
    }
    result = pd.DataFrame({key: score(frame) for key, frame in groups.items()}).T
    result.to_csv("scores.csv", mode="x")
    print(result.round(4).to_string())


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
