"""Check terrain-dependent interval transfer at the four early and 48 development masts."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .daily import sealed
from .first_day import sector
from .holdout import MODEL, SOURCE
from .interval_transfer import evaluate
from .network_spread import scales, terrain
from .operational import locate
from .portable import Frozen
from .produce import digest
from .retain_holdout import HICAR

# Reuse the exact station features from the archived national days.
CASES = (
    (6033440, 6033583, "f50e2d3df511c64c9260a85f0b2a4a0af2bd48cdb6490c30919b577a83b72ebc", 0),
    (6033441, 6033586, "44b7fd773d7f718c3f4d4c8b3be3c66de4adf2438c4e7b4f7d70369775ff3736", 24),
    (
        6033494,
        6033587,
        "766954fd079a3d0cb40baf2fee02f730990cc9256f1ff51591c9f3083e5bc6c0",
        "febdaily-fe5b925",
    ),
    (
        6033541,
        6033588,
        "a02d098ff188decbe6ee306d33ca8dd58344b28084feac849d1331d967368a64",
        "juldaily-be8b520",
    ),
)


def context(model, stations, weather, ends):
    np.testing.assert_array_equal(stations["ids"], weather["ids"])
    np.testing.assert_array_equal(weather["ending_utc"], ends)
    pos = np.searchsorted(stations["ending_utc"], ends)
    np.testing.assert_array_equal(stations["ending_utc"][pos], ends)
    obs = stations["y"][pos]
    x = np.empty((*obs.shape, len(model.names)), dtype="f4")
    for j, k in enumerate(model.names):
        if k.startswith("TOPO_"):
            x[:, :, j] = stations[k]
        elif k == "NWP_SX_500M_10M":
            x[:, :, j] = stations["sx"][np.arange(obs.shape[1]), sector(weather)]
        elif k.startswith("NWP_"):
            x[:, :, j] = weather[k]
        else:
            x[:, :, j] = weather[k][:, None]
    return x, obs


def read(h, model, grid, cycle, job, sha, day):
    source = h / "inputs-spread" / f"cycle-{cycle}"
    original = (source / "sources").read_text().splitlines()
    date = original[2]
    early = isinstance(day, int)
    loc = h / ("early-loo-f9a5b4d" if early else "calibration-d1b7f5d") / "locations.npz"
    station = h / (
        "history-62dbb3a/stations.npz" if early else "calendar-0494f83/months/" + date[:7] + ".npz"
    )
    if (
        original != [SOURCE, HICAR, date, "24", digest(station), MODEL]
        or digest(source / "sample.npz") != sha
        or not (source / "sample.npz.ready").is_file()
    ):
        raise ValueError("changed predictor source")
    with (
        np.load(source / "sample.npz") as w,
        np.load(station) as s,
        np.load(loc) as c,
        np.load(sealed(h / f"intervals-{job}", "sample")) as a,
    ):
        if (
            a["locations_sha"] != digest(loc)
            or set(s["ids"]) & set(a["ids"])
            or not set(a["ids"]) <= set(c["excluded"])
        ):
            raise ValueError("location mismatch or leakage")
        np.testing.assert_array_equal(c["ids"], a["ids"])
        ends = a["ending_utc"]
        np.testing.assert_array_equal(
            ends, np.datetime64(date) + np.arange(1, 25) * np.timedelta64(1, "h")
        )
        x, obs = context(model, s, w, ends)
        np.testing.assert_array_equal(np.isfinite(obs).sum(1), a["loo_count"])
        factors = np.stack(
            [scales(model, row, v, s["TOPO_TPI_2000M"]) for row, v in zip(x, obs, strict=True)]
        )
        err = abs(factors[:, 0] - a["loo_factor"]).max()
        np.testing.assert_allclose(factors[:, 0], a["loo_factor"], rtol=0, atol=1.0e-5)
        use = np.ones(len(c["ids"]), bool) if early else c["test"]
        i, dx = locate(grid["x"], c["e"][use])
        j, dy = locate(grid["y"], c["n"][use])
        if not ((dx > 0) & (dy > 0)).all():
            raise ValueError("off grid")
        group = terrain(grid["TOPO_TPI_2000M"][j, i])
        if early:
            folder = h / "opening-9d1a037"
            ix = slice(day, day + 24)
            with np.load(folder / "observed.npz") as b, np.load(folder / "paired/samples.npz") as g:
                for z in (g, b):
                    if z["coords_sha"] != digest(folder / "coords.npz"):
                        raise ValueError("wrong opening day")
                    np.testing.assert_array_equal(z["ids"], a["ids"])
                    np.testing.assert_array_equal(z["ending_utc"][ix], ends)
                np.testing.assert_array_equal(g["gp"][ix, 0], a["gp"])
                y = b["hourly"][ix]
                centre = g["hybrid"][ix, 0]
                target_group = group
        else:
            with np.load(h / day / "paired.npz") as b:
                np.testing.assert_array_equal(b["posterior_sha"], a["posterior_sha"])
                np.testing.assert_array_equal(b["ids"], a["ids"][use])
                np.testing.assert_array_equal(b["ending_utc"], ends)
                np.testing.assert_array_equal(b["gp"], a["gp"][:, use])
                y = b["obs"]
                centre = b["hybrid"]
                target_group = terrain(b["tpi"])
        print(
            date,
            "LOO error",
            err,
            "grid and mast terrain mismatches",
            (target_group != group).sum(),
        )
        half = (a["upper"][:, use] - a["lower"][:, use]) / 2
        return dict(
            y=y,
            centre=centre,
            half=half,
            pooled=a["loo_factor"][:, None],
            local=factors[:, 1 + group],
            group=target_group,
            ids=a["ids"][use],
        )


def measure(date, d):
    rows = []
    y = d["y"]
    for method, m in [("pooled", d["pooled"]), ("terrain", d["local"]), ("fixed", 1.0)]:
        width = m * d["half"]
        low = (d["centre"] - width).clip(min=0)
        high = d["centre"] + width
        for label, ix in [
            ("all", True),
            ("high", d["group"] == 1),
            ("valley", d["group"] == 2),
            ("above8", y > 8),
        ]:
            use = np.isfinite(y) & ix
            if use.any():
                rows.append(
                    dict(
                        date=date,
                        method=method,
                        group=label,
                        **evaluate(y[use], low[use], high[use]),
                    )
                )
    return rows


def run(h):
    path = h / "portable-be2fa5e/frozen.npz"
    grid = h / "withhold-97fcc84/grid.npz"
    if (
        digest(path) != MODEL
        or digest(grid) != "97ba3b2e9cb22a2cf6b2e18f4c00dd5ae34c312686adfe4cbb01d8102d137f07"
    ):
        raise ValueError("wrong model or terrain")
    gp = Frozen(path)
    with np.load(grid) as g:
        left, right, feb, jul = [read(h, gp, g, *case) for case in CASES]
    early = {}
    for k in left:
        if k in ("ids", "group"):
            np.testing.assert_array_equal(left[k], right[k])
            early[k] = left[k]
        else:
            early[k] = np.concatenate((left[k], right[k]))
    scores = pd.DataFrame(
        measure("opening", early) + measure("storm", feb) + measure("summer", jul)
    )
    scores.to_csv("grid_intervals.csv", mode="x", index=False)
    print(scores[scores.group.isin(["all", "high"])].round(4).to_string(index=False))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
