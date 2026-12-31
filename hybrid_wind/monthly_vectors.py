"""Test observed vector skill against cheap station and cell directions on the same hours."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .corridor_score import FLOW
from .daily import sealed
from .network_spread import PLAN
from .point_year import PLANS
from .produce import digest
from .season_budget import read
from .season_sample import MONTHLY, EIGHT_MONTHS, REPLICATION
from .season_score import losses, pair_scores
from .subcell import PATCH
from .subcell_cases import reference
from .turning_proxy import apply, fit, lengths
from .valley_exposure import ARCHIVE
from .vector_control import controls
from .vector_factors import effects

INTERIM = "8f2c8371641f3f54b1406dbee54a95a5ee2f43ff80d7667c9d45c3acf5f41b10"


def point_direction(h, year, ids, ends, speed):
    if year == 2020:
        path = h.parent / "sek2020/annual-context.npz"
        if digest(path) != ARCHIVE["annual-context"]:
            raise ValueError("wrong development predictors")
        with np.load(path) as a:
            cols = np.flatnonzero(np.isin(a["ids"], ids))
            np.testing.assert_array_equal(a["ids"][cols], ids)
            ix = (ends - np.datetime64("2020-01-01T01")) // np.timedelta64(1, "h")
            np.testing.assert_array_equal(a["t"][ix], ix + 1)
            u, v = [a["NWP_" + k + "_10M_AV"][np.ix_(ix, cols + len(a["context"]))] for k in "UV"]
    else:
        a = read(sealed(h / "flow-6035850", f"flow{year}"), FLOW[year])
        np.testing.assert_array_equal(a["ids"], ids)
        ix = np.searchsorted(a["ending"], ends)
        np.testing.assert_array_equal(a["ending"][ix], ends)
        u, v = [a[k + "_10M_AV"][ix] for k in "UV"]
    np.testing.assert_allclose(np.hypot(u, v), speed, atol=1e-6, rtol=1e-6)
    return u.astype(float), v.astype(float)


def orient(speed, u, v):
    """Assign a local direction to the scalar control. Its vector length equals its speed."""
    return np.stack([speed, *controls(speed, u, v)["gp_speed"]], -1)


def prepare(h, day, sample=None):
    year = int(day[:4])
    folder = "development" if year == 2020 else "transfer"
    p = read(h / f"corridor-{folder}-8893511/predictions-{year}.npz", PREDICTIONS[year])
    plan = read(
        h
        / ("quality-747e56d" if year == 2020 else "quality-reserved-747e56d")
        / f"plan-{year}.npz",
        PLANS.get(year, PLAN),
    )
    if sample is None:
        d, wind, targets, _ = reference(h, day)
        ends = d["ending_utc"]
        np.testing.assert_array_equal(ends, np.datetime64(day, "h") + np.arange(1, 25))
        raw, u, v = [d[k].astype(float) for k in ("rea", "rea_u", "rea_v")]
        models = dict(
            projected=wind,
            rea=np.stack([raw, u, v], -1),
            cell=orient(targets[:, 1], u, v),
            grid_blend=orient(d["blend"], u, v),
            corrected_blend=orient(0.75 * targets[:, 1] + 0.25 * raw, u, v),
        )
        if "hicar" in d:
            models["hicar"] = np.stack([d[k] for k in ("hicar", "hicar_u", "hicar_v")], -1)
    else:
        d = sample
        ends = d["ending"]
        days = {"2019-partial": EIGHT_MONTHS, "2019-monthly": MONTHLY, "2023-monthly": REPLICATION}[
            day
        ]
        required = (
            np.array(sorted(days), dtype="datetime64[D]")[:, None]
            + np.arange(1, 25).astype("timedelta64[h]")
        ).ravel()
        np.testing.assert_array_equal(ends, required)
        models = {
            k: d[k] for k in ("projected", "adjusted", "grid_blend", "corrected_blend", "rea")
        }
        models["cell"] = orient(
            d["directional_cell"], *np.moveaxis(d["rea"][..., 1:].astype(float), -1, 0)
        )
    np.testing.assert_array_equal(plan["ids"], d["ids"])
    np.testing.assert_array_equal(p["ids"], d["ids"])
    ix = np.searchsorted(p["ending"], ends)
    np.testing.assert_array_equal(p["ending"][ix], ends)
    np.testing.assert_array_equal(p["obs"][ix], d["obs"])
    np.testing.assert_array_equal(p["mlwind"][ix], d["mlwind"])
    np.testing.assert_array_equal(plan["smn"], np.isfinite(d["measured"][..., 0]).any(0))
    if plan["ground"].sum() != 17 or (plan["ground"] & plan["smn"]).sum() != 12:
        raise ValueError("changed mast cohort")
    u, v = point_direction(h, year, d["ids"], ends, p["rea"][ix])
    models["point_rea"] = np.stack([p["rea"][ix], u, v], -1)
    for name, key in [("point", "directional"), ("dated_blend", "blend"), ("mlwind", "mlwind")]:
        models[name] = orient(p[key][ix], u, v)
    return ends, d, plan["ground"], models


def sensitivity(delta, ends):
    """Drop each sampled month with its two days, retaining the same stations."""
    month = (ends - np.timedelta64(1, "h")).astype("datetime64[M]")
    used = np.isfinite(delta).any(0)
    values = []
    for m in np.unique(month):
        keep = delta[month != m][:, used]
        if not np.isfinite(keep).any(0).all():
            return {}
        values.append(np.nanmean(keep, 0).mean())
    return dict(omit_min=min(values), omit_max=max(values))


def score(h, day, patch, table, sample=None):
    ends, d, ground, models = prepare(h, day, sample)
    np.testing.assert_array_equal(patch["ids"], d["ids"])
    for k in ("e", "n"):
        if k in d:
            np.testing.assert_array_equal(patch[k], d[k])
    for name in ("point", "corrected_blend", "cell"):
        driver = models["point_rea" if name == "point" else "rea"]
        models[name + "_turn"] = apply(table, models[name], driver[..., 0])
    error = losses(d["obs"], d["measured"], {k: w[..., 0] for k, w in models.items()}, models)
    rows, parts = [], []
    for name, mask in (("all", np.ones_like(ground)), ("10m", ground)):
        meta = {k: patch[k][mask] for k in ("e", "n")}
        subset = {k: {label: v[:, mask] for label, v in x.items()} for k, x in error.items()}
        for row in pair_scores(day, meta, subset):
            x = subset[row["metric"]]
            spread = (
                sensitivity(x["projected"] - x[row["reference"]], ends)
                if sample is not None
                else {}
            )
            rows.append(dict(group=name, **row, **spread))
        _, x, y = np.moveaxis(d["measured"][:, mask], -1, 0)
        wind = models["projected"][:, mask].astype(float)
        valid = np.isfinite(x + y)
        for label in ("grid_blend", "corrected_blend", "point"):
            b = models[label][:, mask].astype(float)
            result = effects(x[valid], y[valid], b[..., 1][valid], b[..., 2][valid], *wind[valid].T)
            terms = {}
            for k, val in result.items():
                g = np.full_like(x, np.nan)
                g[valid] = val
                terms[k] = np.nanmean(g[:, valid.any(0)], 0).mean()
            diff = subset["vector"]["projected"] - subset["vector"][label]
            total = np.nanmean(diff[:, valid.any(0)], 0).mean()
            np.testing.assert_allclose(total, sum(terms.values()), atol=1e-9, rtol=0)
            parts.append(dict(period=day, group=name, reference=label, total=total, **terms))
    return rows, parts, [dict(period=day, **r) for r in lengths(d["measured"], models, ground)]


def run(h, source, sha):
    sample = read(source, sha)
    patch = read(h / "terrain-6036595/patch.npz", PATCH)
    label = "2019-partial" if sha == INTERIM else "2019-monthly"
    table = fit(h)
    data = [score(h, label, patch, table, sample)] + [
        score(h, d, patch, table) for d in ("2020-02-11", "2020-07-15", "2023-01-01")
    ]
    for name, tables in zip(
        ("contrasts", "effects", "lengths"), zip(*data, strict=True), strict=True
    ):
        df = pd.DataFrame([r for t in tables for r in t])
        df.to_csv(name + ".csv", index=False, mode="x")
        if name != "lengths":
            print(
                df[df.period.eq(label) & df.reference.eq("point")].round(4).to_string(index=False)
            )


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
