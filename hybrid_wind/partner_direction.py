"""Separate hourly partner direction checks from six-pair SwissMetNet vector scores."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .produce import digest
from .season_budget import read
from .terrain_support import SAMPLES
from .valley_ceiling import TEN
from .valley_flow import winds
from .valley_signal import gap_counts

FILES = {
    2019: (6037175, "f48167b8303f821acc36536232a78a9f25f619e941ce6088061d802dc093bbb1"),
    2020: (6037178, "3ef0f06961c2eb26df7dc324454b38ffacf07054fb12d8b6326b8c88cfb939f2"),
    2023: (6037179, "c740d1fea2b887a8296028d02f7f9f3d4bee1f9c472355c8a54a9b31bd1e29a7"),
}
SENSORS = {"VSMAD": 4975, "SLFFLU": 1672, "BUF": 606}


def hourly(h, year, p):
    job, sha = FILES[year]
    folder = h / f"directions-{job}"
    path = folder / f"{year + 1}0101T00.csv"
    if digest(path) != sha or not path.with_suffix(".csv.ready").is_file():
        raise ValueError("unverified station data")
    frame = pd.read_csv(path, sep=";")
    frame["end"] = pd.to_datetime(frame.termin, format="%Y%m%d%H%M%S")
    if (
        set(frame.nat_abbr) != set(SENSORS)
        or not frame.nat_abbr.map(SENSORS).eq(frame.station).all()
        or not frame.end.between(f"{year}-01-01 01:00", f"{year + 1}-01-01").all()
        or not frame.end.eq(frame.end.dt.floor("h")).all()
    ):
        raise ValueError("changed sensors or timing")
    for key, quality, limit in [("fkl010h0", "dq", 100), ("dkl010h0", "dq.1", 360)]:
        ok = frame[key].notna()
        if not (frame[key].between(0, limit) & frame[quality].ge(4))[ok].all():
            raise ValueError("invalid report")
    rows = frame.set_index(["nat_abbr", "end"], verify_integrity=True)
    angles = {}
    for site in SENSORS:
        t = rows.loc[site].reindex(p["ending"])
        (j,) = np.flatnonzero(p["ids"] == site)
        valid = np.isfinite(p["obs"][:, j])
        np.testing.assert_allclose(
            t.fkl010h0.to_numpy()[valid], p["obs"][valid, j], atol=2e-6, rtol=0
        )
        angles[site] = np.where(valid, t.dkl010h0, np.nan)
    return angles


def axis_stats(angle):
    """Fit a bidirectional axis by doubling meteorological angles."""
    if not len(angle) or not np.isfinite(angle).all():
        raise ValueError("no valid angles")
    mean = np.exp(2j * np.radians(angle)).mean()
    if abs(mean) < 1e-10:
        raise ValueError("no preferred axis")
    return np.angle(mean, deg=True) / 2 % 180, abs(mean)


def separation(angle, axis):
    return abs((angle - axis + 90) % 180 - 90)


def direction(u, v):
    return np.where(np.hypot(u, v) > 1e-6, np.degrees(np.arctan2(-u, -v)) % 360, np.nan)


def analyze(h):
    axes, summary, grid = {}, {}, []
    for year in FILES:
        label = "development" if year == 2020 else "transfer"
        p = read(h / f"corridor-{label}-8893511/predictions-{year}.npz", PREDICTIONS[year])
        angles = hourly(h, year, p)
        u, v, a, b = winds(h, year, p)
        parent = direction(u, v)
        surface = np.maximum.reduce([p[k] for k in ("rea", "gp", "directional", "mlwind")])
        gap = gap_counts(p["obs"], surface, np.hypot(a, b))["also_aloft"]
        for site in ("VSMAD", "SLFFLU"):
            (j,) = np.flatnonzero(p["ids"] == site)
            obs = p["obs"][:, j]
            angle = angles[site]
            if year == 2019:
                after = p["ending"] > np.datetime64("2019-01-11T00")
                axes[site] = axis_stats(angle[(obs > 8) & after & np.isfinite(angle)])[0]
            axis = axes[site]
            for key, mask in [
                ("strong", obs > 8),
                ("gap", gap[:, j]),
                ("moderate", (obs >= 2.5) & (obs <= 8)),
            ]:
                ok = mask & np.isfinite(angle)
                x = angle[ok]
                best, r = axis_stats(x)
                along = separation(x, axis) <= 22.5
                # The Jan 8-9 storm came from the NNW. Count the opposite separately.
                nnw = abs((x - 337.5 + 180) % 360 - 180) <= 22.5
                sse = abs((x - 157.5 + 180) % 360 - 180) <= 22.5
                m = ok & np.isfinite(parent[:, j])
                summary[year, site, key] = dict(
                    total=mask.sum(),
                    valid=len(x),
                    axis=axis,
                    best=best,
                    concentration=r,
                    along=along.sum(),
                    nnw=nnw.sum(),
                    sse=sse.sum(),
                    parent_n=m.sum(),
                    parent_along=(separation(parent[m, j], axis) <= 22.5).sum(),
                )
        if year in SAMPLES:
            periods = {str(year): SAMPLES[year]}
            if year == 2019:
                periods["ten"] = TEN
            for period, (folder, sha) in periods.items():
                d = read(h / folder / "sample.npz", sha)
                ix = np.searchsorted(p["ending"], d["ending"])
                np.testing.assert_array_equal(p["ending"][ix], d["ending"])
                np.testing.assert_array_equal(p["ids"], d["ids"])
                np.testing.assert_array_equal(p["obs"][ix], d["obs"])
                for site in axes:
                    (j,) = np.flatnonzero(p["ids"] == site)
                    y = d["obs"][:, j]
                    measured = angles[site][ix]
                    fields = {
                        k: direction(*d[k][:, j, 1:].T)
                        for k in ("rea", "background", "adjusted", "projected")
                    }
                    good = np.isfinite(measured) & np.isfinite(list(fields.values())).all(0)
                    for mode, sel in [("strong", y > 8), ("moderate", (y >= 2.5) & (y <= 8))]:
                        ok = good & sel
                        for method, z in fields.items():
                            errors = abs((z[ok] - measured[ok] + 180) % 360 - 180)
                            grid.append(
                                dict(
                                    period=period,
                                    site=site,
                                    group=mode,
                                    method=method,
                                    total=sel.sum(),
                                    n=ok.sum(),
                                    degrees=errors.mean() if ok.any() else np.nan,
                                    over90=(errors > 90).sum(),
                                    predicted=d[method][ok, j, 0].mean() if ok.any() else np.nan,
                                    observed=y[ok].mean() if ok.any() else np.nan,
                                )
                            )
    frame = pd.DataFrame.from_dict(summary, orient="index")
    frame.index.names = ["year", "site", "group"]
    frame.to_csv("axes.csv", mode="x")
    pd.DataFrame(grid).to_csv("national.csv", index=False, mode="x")


if __name__ == "__main__":
    analyze(Path(sys.argv[1]))
