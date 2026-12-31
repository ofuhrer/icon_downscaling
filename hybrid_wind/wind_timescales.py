"""Locate error at station, UTC day and within-day scales without fitting a correction."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .monthly_sensitivity import SHA
from .season_budget import groups, read
from .turning_proxy import apply, fit
from .point_year import PLANS
from .subcell import PATCH
from .score_pair import spatial_difference
from .season_sample import MONTHLY, REPLICA_BATCHES, REPLICATION, REPLICA_INTERIM


def split(ending, obs, pred):
    """Orthogonal decomposition by site with report weights within site, for scalars or UV."""
    if (
        obs.shape != pred.shape
        or obs.ndim not in (2, 3)
        or (obs.ndim == 3 and obs.shape[2] != 2)
        or ending.shape != (len(obs),)
        or not len(obs)
        or np.any(np.isnat(ending))
        or np.any(np.diff(ending) <= np.timedelta64(0, "h"))
        or not np.array_equal(ending, ending.astype("datetime64[h]"))
    ):
        raise ValueError("misaligned series or hours")
    y, x = (np.asarray(v, dtype=float).reshape(*v.shape[:2], -1) for v in (obs, pred))
    good = np.isfinite(y).all(-1)
    if not good.any(0).all() or not np.isfinite(x[good]).all():
        raise ValueError("empty site or missing forecast")
    # The midnight observation closes the preceding day's final interval.
    days = (ending - np.timedelta64(1, "h")).astype("datetime64[D]")
    _, ix = np.unique(days, return_inverse=True)
    ix = ix.ravel()
    count = good.sum(0)
    by_day = np.zeros((ix.max() + 1, len(count)), int)
    np.add.at(by_day, ix, good)

    def centre(v):
        clean = np.where(good[..., None], v, 0.0)
        total = np.zeros((*by_day.shape, clean.shape[-1]))
        np.add.at(total, ix, clean)
        avg = total / np.maximum(by_day, 1)[..., None]
        return np.where(good[..., None], clean - avg[ix], 0.0), avg, clean.sum(0) / count[:, None]

    yf, yd, ym = centre(y)
    xf, xd, xm = centre(x)
    offset = xm - ym
    fixed = (offset**2).sum(-1)
    between = ((xd - yd - offset) ** 2).sum(-1)

    def inner(a, b):
        return (a * b).sum((0, 2)) / count

    err = np.where(good[..., None], x - y, 0.0)
    result = dict(
        hours=count,
        days=(by_day > 0).sum(0),
        mean_distance=np.linalg.norm(err, axis=-1).sum(0) / count,
        total=inner(err, err),
        station=fixed,
        daily=(by_day * between).sum(0) / count,
        within=inner(xf - yf, xf - yf),
        obs_var=inner(yf, yf),
        pred_var=inner(xf, xf),
        cross=inner(xf, yf),
    )
    np.testing.assert_allclose(
        result["total"], fixed + result["daily"] + result["within"], atol=1e-10, rtol=1e-10
    )
    return result


def summarize(label, ending, ids, tpi, forecasts):
    out = []
    sites = []
    for metric, (y, models) in forecasts.items():
        keep = (np.isfinite(y) if y.ndim == 2 else np.isfinite(y).all(2)).any(0)
        for name, values in models.items():
            d = split(ending, y[:, keep], values[:, keep])
            sites.append(
                pd.DataFrame(
                    dict(
                        period=label, metric=metric, method=name, site=ids[keep], tpi=tpi[keep], **d
                    )
                )
            )
            for group, use in groups(tpi[keep]).items():
                if not use.any():
                    continue
                means = {k: a[use].mean() for k, a in d.items() if k not in ("hours", "days")}
                den = np.sqrt(means["pred_var"] * means["obs_var"])
                out.append(
                    dict(
                        period=label,
                        metric=metric,
                        method=name,
                        group=group,
                        sites=use.sum(),
                        hours=d["hours"][use].sum(),
                        ratio=np.sqrt(means["pred_var"] / means["obs_var"])
                        if means["obs_var"]
                        else np.nan,
                        alignment=means["cross"] / den if den else np.nan,
                        **means,
                    )
                )
    return pd.DataFrame(out), pd.concat(sites, ignore_index=True)


def point(h, year):
    tag = "development" if year == 2020 else "transfer"
    return read(h / f"corridor-{tag}-8893511/predictions-{year}.npz", PREDICTIONS[year])


def annual(h, year):
    p = point(h, year)
    models = {k: p[k] for k in ("rea", "mlwind", "blend", "directional", "hicar") if k in p}
    models["point_blend"] = 0.75 * p["mlwind"] + 0.25 * p["rea"]
    return summarize(str(year), p["ending"], p["ids"], p["tpi"], dict(speed=(p["obs"], models)))


def validate(p, s, dates):
    hours = (np.asarray(sorted(dates), dtype="datetime64[h]")[:, None] + np.arange(1, 25)).ravel()
    np.testing.assert_array_equal(s["ending"], hours)
    np.testing.assert_array_equal(s["ids"], p["ids"])
    ix = np.searchsorted(p["ending"], hours)
    np.testing.assert_array_equal(p["ending"][ix], hours)
    for k, name in (("obs", "obs"), ("mlwind", "mlwind"), ("directional", "directional_point")):
        np.testing.assert_array_equal(p[k][ix], s[name])
    np.testing.assert_array_equal(s["point_blend"], 0.75 * p["mlwind"][ix] + 0.25 * p["rea"][ix])


def grid(label, p, s, table, mask=None, paired=None):
    model_names = ("rea", "background", "adjusted", "projected", "grid_blend", "corrected_blend")
    if mask is None:
        mask = slice(None)
    y = s["obs"][mask]
    v = s["measured"][mask, ..., 1:]
    if paired is not None:
        y = np.where(np.isfinite(paired[0]), y, np.nan)
        v = np.where(np.isfinite(paired[1]).all(-1)[..., None], v, np.nan)
    speed = {k: s[k][mask, :, 0] for k in model_names}
    speed.update(
        {k: s[k][mask] for k in ("mlwind", "point_blend", "directional_point", "directional_cell")}
    )
    uv = {k: s[k][mask, :, 1:] for k in model_names}
    uv["corrected_turn"] = apply(table, s["corrected_blend"][mask], s["rea"][mask, :, 0])[..., 1:]
    return summarize(
        label, s["ending"][mask], s["ids"], p["tpi"], dict(speed=(y, speed), vector=(v, uv))
    )


def contrasts(sites, patch, ground):
    """Spatial sensitivity of equal-site differences on the same UTC intervals."""
    rows = []
    for (period, metric), frame in sites.groupby(["period", "metric"], sort=False):
        target = "projected" if "projected" in set(frame.method) else "directional"
        a = frame[frame.method == target].set_index("site")
        ix = pd.Index(patch["ids"]).get_indexer(a.index)
        if min(ix) < 0 or len(set(ix)) != len(ix):
            raise ValueError("missing or duplicated sites")
        for name, other in frame.groupby("method", sort=False):
            if name == target:
                continue
            b = other.set_index("site")
            pd.testing.assert_frame_equal(
                a[["hours", "days", "obs_var"]], b[["hours", "days", "obs_var"]]
            )
            for group, use in (("all", np.ones(len(ix), bool)), ("10m", ground[ix])):
                loc = ix[use]
                for key in ("total", "station", "daily", "within"):
                    x, y = a[key].to_numpy()[use], b[key].to_numpy()[use]
                    diff = x - y
                    omit = (diff.sum() - diff) / (len(x) - 1)
                    check = spatial_difference(
                        patch["e"][loc], patch["n"][loc], np.zeros_like(x), x, y
                    )
                    rows.append(
                        dict(
                            period=period,
                            metric=metric,
                            group=group,
                            component=key,
                            method=target,
                            reference=name,
                            sites=len(x),
                            hours=a.hours.to_numpy()[use].sum(),
                            mse=x.mean(),
                            control=y.mean(),
                            change=diff.mean(),
                            low=check["low"],
                            high=check["high"],
                            better=check["sites_better"],
                            omit_min=omit.min(),
                            omit_max=omit.max(),
                        )
                    )
    return pd.DataFrame(rows)


def vector_groups(sites, standard):
    """Keep the four largest 2019 estimated gains fixed when testing 2023."""
    chosen = {"BUF", "COV", "PIL", "ROE"}
    rows = []
    vectors = sites[sites.metric.eq("vector")]
    for period, frame in vectors.groupby("period", sort=False):
        wide = frame.pivot(index="site", columns="method", values="mean_distance")
        if not chosen <= set(wide.index) or chosen & standard or wide.isna().any().any():
            raise ValueError("incomplete vector comparison or changed mast group")
        top = wide.index.isin(chosen)
        for group, use in (
            ("all", np.ones(len(top), bool)),
            ("10m", wide.index.isin(standard)),
            ("four", top),
            ("others", ~top),
        ):
            w = wide[use]
            for comparator in ("corrected_turn", "adjusted", "grid_blend", "background"):
                delta = w.projected - w[comparator]
                rows.append(
                    dict(
                        period=period,
                        group=group,
                        reference=comparator,
                        sites=len(w),
                        projected=w.projected.mean(),
                        control=w[comparator].mean(),
                        change=delta.mean(),
                        better=(delta < 0).sum(),
                    )
                )
    return pd.DataFrame(rows)


def run(h, old, replica=None):
    table = fit(h)
    tables = [annual(h, y) for y in (2019, 2020, 2023)]
    a = point(h, 2019)
    s = read(old, SHA)
    validate(a, s, MONTHLY)
    tables.append(grid("national19", a, s, table))
    if replica:
        path, sha, which = replica
        days = {
            "eight": REPLICA_BATCHES[0] + REPLICA_BATCHES[1],
            "sixteen": REPLICA_INTERIM,
            "all": REPLICATION,
            **{str(i): batch for i, batch in enumerate(REPLICA_BATCHES, 1)},
        }[which]
        b = point(h, 2023)
        r = read(Path(path), sha)
        validate(b, r, days)
        for k in ("ids", "tpi"):
            np.testing.assert_array_equal(a[k], b[k])
        dates = np.asarray(sorted("2019" + d[4:] for d in days), dtype="datetime64[h]")
        hrs = (dates[:, None] + np.arange(1, 25)).ravel()
        ix = np.searchsorted(s["ending"], hrs)
        np.testing.assert_array_equal(s["ending"][ix], hrs)
        tables.extend(
            [
                grid("national23", b, r, table),
                grid("paired19", a, s, table, ix, (r["obs"], r["measured"][..., 1:])),
                grid("paired23", b, r, table, None, (s["obs"][ix], s["measured"][ix, ..., 1:])),
            ]
        )
    patch = read(h / "terrain-6036595/patch.npz", PATCH)
    plan = read(h / "quality-reserved-747e56d/plan-2019.npz", PLANS[2019])
    for f in (patch, plan):
        np.testing.assert_array_equal(f["ids"], a["ids"])
    for name, frames in zip(
        ("timescales", "station_timescales"), zip(*tables, strict=True), strict=True
    ):
        frame = pd.concat(frames, ignore_index=True)
        frame.to_csv(name + ".csv", index=False, mode="x")
        if name == "station_timescales":
            standard = set(plan["ids"][plan["ground"]])
            vector_groups(frame, standard).to_csv("vector_groups.csv", index=False, mode="x")
            contrasts(frame, patch, plan["ground"]).to_csv("contrasts.csv", index=False, mode="x")


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:])
