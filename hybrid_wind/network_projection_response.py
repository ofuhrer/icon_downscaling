"""Align network perturbations at points and grid cells, with a repeated-hour check."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd

from .network_change import read
from .network_projection import NAMES
from .network_projection_score import check
from .score_directions import angle_error


def repeat(short, full):
    """Compare every source, station, interval and national diagnostic in the overlap."""
    if len(short["ending"]) != 1 or not np.all(np.diff(full["ending"]) == np.timedelta64(1, "h")):
        raise ValueError("invalid overlap")
    (row,) = np.flatnonzero(full["ending"] == short["ending"][0])
    if set(short) != set(full):
        raise ValueError("missing diagnostics")
    static = {"ids", "members", "names", "stages", "groups", "mask", "sample", "revision", "tpi"}
    for key, b in full.items():
        expected = (
            b if key in static else b[:, row : row + 1] if key == "counts" else b[row : row + 1]
        )
        np.testing.assert_array_equal(short[key], expected, err_msg=key)


def responses(h, day, p):
    _, _, point = read(h, int(day[:4]))
    np.testing.assert_array_equal(p["ids"], point["ids"])
    ix = np.searchsorted(point["ending"], p["ending"])
    np.testing.assert_array_equal(p["ending"], point["ending"][ix])
    base = p["dated_winds"]
    rows = []
    for k in NAMES[1:]:
        wind = p[k + "_winds"]
        valid = (np.hypot(*np.moveaxis(base[..., 1:], -1, 0)) >= 1) & (
            np.hypot(*np.moveaxis(wind[..., 1:], -1, 0)) >= 1
        )
        angle = np.full(valid.shape, np.nan)
        angle[valid] = angle_error(*base[valid, 1:].T, *wind[valid, 1:].T)
        change = p[k + "_sites"] - p["dated_sites"]
        diffs = {
            "point": point[k][ix] - point["dated"][ix],
            "gp": change[:, 0],
            "directional": change[:, 1],
            "bounded": change[:, 2],
            "adjusted": change[:, 3],
            "projected": wind[..., 0] - base[..., 0],
            "vector": np.hypot(*np.moveaxis((wind - base)[..., 1:], -1, 0)),
        }
        if not all(np.isfinite(x).all() for x in diffs.values()):
            raise ValueError("incomplete station shift")
        rows.append(
            pd.DataFrame(
                dict(
                    day=day,
                    method=k,
                    site=np.tile(p["ids"], len(ix)),
                    ending_utc=np.repeat(p["ending"], len(p["ids"])),
                    angle=angle.ravel(),
                    **{name: v.ravel() for name, v in diffs.items()},
                )
            )
        )
    return pd.concat(rows, ignore_index=True)


def block_context(shifts, ix):
    """Compare the window to disjoint blocks aligned at the same UTC hour."""
    ix = np.asarray(ix)
    if (
        ix.ndim != 1
        or not len(ix)
        or ix[0] < 0
        or ix[-1] >= len(shifts)
        or not np.all(np.diff(ix) == 1)
        or len(ix) > 24
        or not np.isfinite(shifts).all()
    ):
        raise ValueError("expected one complete within-year window")
    starts = np.arange(ix[0] % 24, len(shifts) - len(ix) + 1, 24)
    times = starts[:, None] + np.arange(len(ix))
    avg = abs(shifts[times]).mean(axis=(1, 2))
    value = abs(shifts[ix]).mean()
    return dict(
        days=len(avg),
        selected=value,
        percentile=100 * np.mean(avg <= value),
        median=np.median(avg),
        annual=abs(shifts).mean(),
    )


def run(h, pilot, windows):
    date, short = check(h, pilot)
    cases = [check(h, w) for w in windows]
    if len(cases) != len(set(k for k, _ in cases)):
        raise ValueError("duplicate day")
    repeat(short, dict(cases)[date])
    print("all overlapping fields and statistics identical")
    values = pd.concat([responses(h, *case) for case in cases], ignore_index=True)
    values.to_csv("effects.csv", mode="x", index=False)
    context = []
    for day, p in cases:
        _, _, point = read(h, int(day[:4]))
        ix = np.searchsorted(point["ending"], p["ending"])
        for method in NAMES[1:]:
            diff = point[method] - point["dated"]
            for label, sites in (("all", slice(None)), ("Ricken", p["ids"] == "MMRIC")):
                stats = block_context(diff[:, sites], ix)
                context.append(dict(day=day, method=method, group=label, **stats))
    pd.DataFrame(context).to_csv("context.csv", mode="x", index=False)
    reports = []
    for label, selection in (("all", values), ("Ricken", values[values.site == "MMRIC"])):
        for method, d in selection.groupby("method"):
            a = d.adjusted.to_numpy()
            b = d.projected.to_numpy()
            keep = abs(a) >= 0.1
            reports.append(
                dict(
                    group=label,
                    method=method,
                    n=len(d),
                    above01=keep.sum(),
                    same_sign=((a * b > 0) & keep).sum(),
                    point_abs=d.point.abs().mean(),
                    directional_abs=d.directional.abs().mean(),
                    adjusted_abs=abs(a).mean(),
                    projected_abs=abs(b).mean(),
                    projection_effect=abs(a - b).mean(),
                    angle_n=d.angle.count(),
                    angle_mean=d.angle.mean(),
                    angle95=d.angle.quantile(0.95),
                )
            )
    summary = pd.DataFrame(reports)
    summary.to_csv("summary.csv", mode="x", index=False)
    print(summary.round(5).to_string(index=False))


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), list(map(Path, sys.argv[3:])))
