"""Check if year-to-year changes of the observed wind axis persist at similar forcing."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .partner_direction import FILES, axis_stats, direction, hourly
from .season_budget import read
from .valley_flow import winds


def aggregate(frame):
    # One vote per hour at a site. A reversal of 180 degrees preserves the axis.
    return frame.groupby(["month", "sector", "speed", "strong"]).agg(
        n=("angle", "size"), c=("c", "mean"), s=("s", "mean")
    )


def matched(left, right):
    """Give each year identical weight in common cells, capped by the smaller count."""
    both = aggregate(left).join(aggregate(right), lsuffix="_a", rsuffix="_b", how="inner")
    weights = both[["n_a", "n_b"]].min(axis=1)
    if weights.sum() == 0:
        raise ValueError("no shared weather")
    a, b = [
        np.average(both["c_" + suffix] + 1j * both["s_" + suffix], weights=weights)
        for suffix in "ab"
    ]
    if min(abs(a), abs(b)) < 1e-10:
        raise ValueError("undefined axis")
    return dict(
        effective=int(weights.sum()),
        a=np.angle(a, deg=True) / 2 % 180,
        b=np.angle(b, deg=True) / 2 % 180,
        delta=np.angle(b * a.conjugate(), deg=True) / 2,
        r_a=abs(a),
        r_b=abs(b),
    )


def run(h):
    frames = {}
    monthly = []
    for year in FILES:
        label = "development" if year == 2020 else "transfer"
        p = read(h / f"corridor-{label}-8893511/predictions-{year}.npz", PREDICTIONS[year])
        angles = hourly(h, year, p)
        u, v, *_ = winds(h, year, p)
        for site in ("VSMAD", "SLFFLU"):
            (j,) = np.flatnonzero(p["ids"] == site)
            y = p["obs"][:, j]
            raw = p["rea"][:, j]
            angle = angles[site]
            take = (y >= 2.5) & np.isfinite(angle) & (raw >= 1)
            uv = direction(u[:, j], v[:, j])[take]
            t = pd.DatetimeIndex(p["ending"][take] - np.timedelta64(1, "h"))
            z = np.exp(2j * np.radians(angle[take]))
            frame = pd.DataFrame(
                dict(
                    month=t.month,
                    angle=angle[take],
                    c=z.real,
                    s=z.imag,
                    sector=np.floor((uv + 15) % 360 / 30),
                    speed=np.digitize(raw[take], [2.5, 5, 8]),
                    strong=y[take] > 8,
                )
            )
            frames[site, year] = frame
            for month, f in frame.groupby("month"):
                axis, r = axis_stats(f.angle.to_numpy())
                monthly.append(dict(site=site, year=year, month=month, n=len(f), axis=axis, r=r))
    pd.DataFrame(monthly).to_csv("monthly.csv", index=False, mode="x")
    rows = []
    for site in ("VSMAD", "SLFFLU"):
        for year in (2020, 2023):
            a, b = frames[site, 2019], frames[site, year]
            for m in [0, *range(1, 13)]:
                x, y = [f[f.month == m] if m else f for f in (a, b)]
                if x.empty or y.empty:
                    continue
                rows.append(
                    dict(site=site, year=year, month=m, n_a=len(x), n_b=len(y), **matched(x, y))
                )
    pd.DataFrame(rows).to_csv("matched.csv", index=False, mode="x")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
