"""Can a linear wind trend from the adjacent REA-L hours replace within-hour cancellation?"""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional_transfer import CASES
from .corridor_events import PREDICTIONS
from .daily import sealed
from .monthly_vectors import INTERIM, orient, prepare
from .season_budget import read
from .season_score import pair_scores
from .subcell import PATCH
from .turning import retention
from .turning_proxy import fit, predict, apply, lengths

TEN = {
    "2020-02-11": (6034114, "05747d1635c87e4eaa8b93bb381869f300a300d87f5c7f81bf3e99daafb58ed4"),
    "2020-07-15": (6034118, "8f39ddb53634e3f2dc48f34aa8a2349d7643e854fa8308200b13128e07e59326"),
}


def linear(ends, uv):
    """Return interior hours and reconstructed vector-to-scalar ratio, never bridge gaps."""
    if (
        ends.ndim != 1
        or uv.ndim != 3
        or uv.shape[0] != len(ends)
        or uv.shape[2] != 2
        or not np.isfinite(uv).all()
    ):
        raise ValueError("expected time, site and two components")
    step = np.diff(ends)
    if np.any(step <= np.timedelta64(0, "h")):
        raise ValueError("unordered hours")
    consecutive = step == np.timedelta64(1, "h")
    i = np.flatnonzero(consecutive[:-1] & consecutive[1:]) + 1
    if not len(i):
        raise ValueError("no adjacent hours")
    # Centres of the six ten-minute subintervals relative to the hourly midpoint.
    offsets = np.arange(-5, 6, 2) / 12
    slope = (uv[i + 1] - uv[i - 1]) * 0.5
    bins = uv[i, None] + offsets[None, :, None, None] * slope[:, None]
    return i, retention(bins[..., 0], bins[..., 1])


def vector_loss(obs, wind, scale=1):
    return np.hypot(wind[..., 1] * scale - obs[..., 1], wind[..., 2] * scale - obs[..., 2])


def daily_case(h, label, patch, table, sample=None):
    ends, d, ground, models = prepare(h, label, sample)
    np.testing.assert_array_equal(d["ids"], patch["ids"])
    rows, diagnostics = [], []
    for baseline, driver in (("point", "point_rea"), ("corrected_blend", "rea")):
        ix, r = linear(ends, models[driver][..., 1:].astype(float))
        estimated = predict(table, models[driver][ix, ..., 0])
        obs = d["measured"][ix]
        wind = models[baseline][ix]
        loss = dict(
            projected=vector_loss(obs, models["projected"][ix]),
            plain=vector_loss(obs, wind),
            trend=vector_loss(obs, wind, r),
            symmetric=vector_loss(obs, wind, estimated),
        )
        if label in TEN and driver == "rea":
            job, sha = TEN[label]
            t = read(sealed(h / f"turning-{job}", "sample"), sha)
            for key in ("ids", "ending_utc", "posterior_sha", "product_sha"):
                np.testing.assert_array_equal(t[key], d[key])
            ratio = t["ratio"][ix]
            loss["ten_minute"] = vector_loss(obs, wind, ratio)
            diagnostics.append(
                dict(
                    day=label,
                    n=r.size,
                    actual=ratio.mean(),
                    trend=r.mean(),
                    symmetric=estimated.mean(),
                    symmetric_mae=abs(estimated - ratio).mean(),
                    trend_mae=abs(r - ratio).mean(),
                    unit_mae=abs(1 - ratio).mean(),
                )
            )
        for group, mask in (("all", np.ones_like(ground)), ("10m", ground)):
            meta = {k: patch[k][mask] for k in ("e", "n")}
            subset = {k: v[:, mask] for k, v in loss.items()}
            rows.extend(
                dict(group=group, baseline=baseline, **row)
                for row in pair_scores(label, meta, dict(vector=subset))
            )
    return rows, diagnostics


def point_winds(h, year):
    p = read(h / f"corridor-transfer-8893511/predictions-{year}.npz", PREDICTIONS[year])
    folder, sha = CASES[year][-2:]
    a = read(h / folder / "vector_year.npz", sha)
    sites = np.isin(p["ids"], a["ids"])
    np.testing.assert_array_equal(p["ids"][sites], a["ids"])
    np.testing.assert_array_equal(p["ending"], a["ending_utc"])
    np.testing.assert_array_equal(np.isfinite(p["obs"][:, sites]), a["good"])
    np.testing.assert_array_equal(p["rea"][:, sites], a["station_rea"])
    u, v = a["u"].astype(float), a["v"].astype(float)
    wind = orient(p["directional"][:, sites], u, v)
    return a, wind


def point_year(h, year, table):
    a, wind = point_winds(h, year)
    ix, r = linear(a["ending_utc"], np.stack([a["u"], a["v"]], -1).astype(float))
    obs = a["measured"][ix]
    loss0 = vector_loss(obs, wind[ix])
    loss1 = vector_loss(obs, wind[ix], r)
    est = predict(table, a["station_rea"][ix])
    loss2 = vector_loss(obs, wind[ix], est)
    rows = []
    for group, mask in (("all", np.ones_like(a["ground"])), ("10m", a["ground"])):
        for name, select in (
            ("all", True),
            ("light", obs[..., 0] < 1),
            ("strong", obs[..., 0] > 8),
        ):
            ok = np.isfinite(loss0) & mask & select
            keep = ok.any(0)
            if not keep.any():
                continue

            def avg(x):
                return np.nanmean(np.where(ok, x, np.nan)[:, keep], 0)

            err0, err1 = avg(loss0), avg(loss1)
            err2 = avg(loss2)
            # Compare the scalar-to-vector relation separately from vector forecast skill.
            mag = obs[..., 0]
            true = np.divide(
                np.hypot(obs[..., 1], obs[..., 2]),
                mag,
                out=np.full_like(mag, np.nan),
                where=mag >= 1.0,
            )

            def discrepancy(scale):
                valid = ok & np.isfinite(true)
                if not valid.any():
                    return np.nan
                return np.nanmean(
                    np.where(valid, abs(true - scale), np.nan)[:, valid.any(0)], axis=0
                ).mean()

            rows.append(
                dict(
                    year=year,
                    group=group,
                    selection=name,
                    n=ok.sum(),
                    sites=keep.sum(),
                    plain=err0.mean(),
                    trend=err1.mean(),
                    symmetric=err2.mean(),
                    better=(err2 < err0).sum(),
                    unit_mae=discrepancy(1.0),
                    trend_mae=discrepancy(r),
                    symmetric_mae=discrepancy(est),
                )
            )
    full = lengths(
        a["measured"],
        dict(point=wind, point_turn=apply(table, wind, a["station_rea"])),
        a["ground"],
    )
    return rows, [dict(year=year, **r) for r in full]


def run(h, source, sha):
    sample = read(source, sha)
    patch = read(h / "terrain-6036595/patch.npz", PATCH)
    label = "2019-partial" if sha == INTERIM else "2019-monthly"
    proxy = fit(h)
    proxy.to_csv("proxy.csv", index=False, mode="x")
    outputs = [daily_case(h, label, patch, proxy, sample)] + [
        daily_case(h, k, patch, proxy) for k in (*TEN, "2023-01-01")
    ]
    for key, parts in zip(("contrasts", "ratios"), zip(*outputs, strict=True), strict=True):
        pd.DataFrame([r for rows in parts for r in rows]).to_csv(
            key + ".csv", index=False, mode="x"
        )
    series = [point_year(h, year, proxy) for year in (2019, 2023)]
    pd.DataFrame([r for _, stats in series for r in stats]).to_csv(
        "year_lengths.csv", index=False, mode="x"
    )
    table = pd.DataFrame([r for rows, _ in series for r in rows])
    table.to_csv("years.csv", index=False, mode="x")
    print(table.round(5).to_string(index=False))


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
