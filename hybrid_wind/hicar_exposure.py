"""Can a fixed 2020 HICAR response replace a daily dynamical simulation at held-out sites?"""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .annual import paired_changes
from .conditional import HOUR, blocks
from .corridor_events import PREDICTIONS
from .corridor_score import FLOW
from .daily import sealed
from .dense_score import speed_metrics
from .flow_inputs import POINTS
from .produce import digest
from .season_budget import read
from .valley_exposure import ARCHIVE

ATLAS = "141b495570cb21b2f23e0e9b93077a3521b3d6d3b7bb7243f966c66aff1fe799"


def sectors(u, v):
    """Linear circular interpolation between eight flow directions at model level 71."""
    if u.ndim != 2 or u.shape != v.shape or not np.isfinite(u + v).all():
        raise ValueError("invalid flow vectors")
    direction = np.arctan2(v.astype(float), u.astype(float)) * (4 / np.pi)
    # A calm vector does not identify a sector.
    calm = (u == 0) & (v == 0)
    for k in range(8):
        weight = np.maximum(1 - abs((direction - k + 4) % 8 - 4), 0)
        yield np.where(calm, 1 / 8, weight)


def ratios(rea, wind, u, v):
    """Fit on simulations alone. Shrink each sector by one week at the site mean."""
    if (
        rea.shape != wind.shape
        or u.shape != rea.shape
        or not len(rea)
        or not np.isfinite(rea + wind).all()
        or np.any((rea < 0) | (wind < 0))
        or np.any(rea.sum(0) <= 0)
    ):
        raise ValueError("incomplete training winds")
    x, y = rea.astype(float), wind.astype(float)
    prior_x, prior_y = 168 * x.mean(0), 168 * y.mean(0)
    tab = np.stack([((w * y).sum(0) + prior_y) / ((w * x).sum(0) + prior_x) for w in sectors(u, v)])
    return prior_y / prior_x, tab


def predict(table, rea, u, v):
    if (
        table.shape != (8, rea.shape[1])
        or rea.shape != u.shape
        or not np.isfinite(rea).all()
        or (rea < 0).any()
        or not np.isfinite(table).all()
        or (table < 0).any()
    ):
        raise ValueError("invalid exposure or reference")
    return rea * sum(w * a for w, a in zip(sectors(u, v), table, strict=True))


def development(h):
    p = read(h / "corridor-development-8893511/predictions-2020.npz", PREDICTIONS[2020])
    folder = h.parent / "sek2020"
    for file, sha in (
        ("grid", ARCHIVE["grid"]),
        ("annual-context", ARCHIVE["annual-context"]),
        ("atlasH", ATLAS),
    ):
        if digest(folder / (file + ".npz")) != sha:
            raise ValueError("changed HICAR atlas, grid or weather")
    t = p["ending"]
    ix = (t - np.datetime64("2020-01-01T01")) // HOUR
    with (
        np.load(folder / "annual-context.npz") as a,
        np.load(folder / "grid.npz") as g,
        np.load(folder / "atlasH.npz") as b,
    ):
        np.testing.assert_array_equal(a["ids"], g["sites"])
        cols = np.flatnonzero(np.isin(a["ids"], p["ids"]))
        np.testing.assert_array_equal(a["ids"][cols], p["ids"])
        if len(cols) != 48 or set(p["ids"]) & set(a["context"]):
            raise ValueError("unexpected targets")
        np.testing.assert_array_equal(a["t"][ix], ix + 1)
        j = np.ix_(ix, cols + len(a["context"]))
        np.testing.assert_array_equal(a["NWP_WSPEED_10M_AV"][j], p["rea"])
        u, v = [a["NWP_" + k + "_ml71"][j] for k in "UV"]
        coarse = b["sites"][np.ix_(ix, cols)]
        e, n = [g[k][cols] for k in ("sx", "sy")]
    return p, (u, v), coarse, e, n


def transfer(h, year, dev):
    p = read(h / f"corridor-transfer-8893511/predictions-{year}.npz", PREDICTIONS[year])
    a = read(sealed(h / "flow-6035850", f"flow{year}"), FLOW[year])
    if a["reference"] != POINTS[year][1]:
        raise ValueError("wrong flow sample")
    for k in ("ids", "tpi"):
        np.testing.assert_array_equal(p[k], dev[k])
    for k in ("ids", "ending"):
        np.testing.assert_array_equal(a[k], p[k])
    np.testing.assert_array_equal(a["WSPEED_10M_AV"], p["rea"])
    return p, (a["U_ml71"], a["V_ml71"])


def partition(year, src, when):
    if year == 2020:
        np.testing.assert_array_equal(src, when)
        yield from blocks(src)
        return
    start = src - HOUR
    train = (start >= np.datetime64("2020-01-08")) & (start < np.datetime64("2020-12-31T22"))
    if (
        year not in (2019, 2023)
        or train.sum() != 8590
        or not np.all((when - HOUR).astype("datetime64[Y]") == np.datetime64(str(year)))
    ):
        raise ValueError("invalid transfer window")
    yield train, np.ones(len(when), bool)


def estimate(dev, source, coarse, year, when, raw, flow):
    out = {k: np.full(raw.shape, np.nan) for k in ("native", "coarse", "static")}
    for train, hold in partition(year, dev["ending"], when):
        if np.isfinite(out["native"][hold]).any():
            raise ValueError("duplicate test rows")
        for name, y in [("native", dev["hicar"]), ("coarse", coarse)]:
            annual, table = ratios(dev["rea"][train], y[train], *(a[train] for a in source))
            out[name][hold] = predict(table, raw[hold], *(a[hold] for a in flow))
            if name == "native":
                out["static"][hold] = annual * raw[hold]
    if any(not np.isfinite(a).all() for a in out.values()):
        raise ValueError("uncovered period")
    return out


def score(year, p, out, e, n):
    y = p["obs"]
    raw = p["rea"]
    directional = p["directional"]
    ml = p["mlwind"]
    delta = 0.25 * (out["native"] - out["coarse"])
    models = dict(
        rea=raw,
        mlwind=ml,
        point_blend=0.75 * ml + 0.25 * raw,
        directional=directional,
        **out,
        adjusted=np.maximum(directional + delta, 0),
    )
    for k, v in out.items():
        models["blend_" + k] = 0.75 * ml + 0.25 * v
    if year == 2020:
        models.update(hicar=p["hicar"], blend_hicar=0.75 * ml + 0.25 * p["hicar"])
    summaries, sites, changes = [], [], []
    groups = dict(
        all=np.ones(len(e), bool),
        valley=p["tpi"] < -50,
        high=p["tpi"] > 50,
        other_valley=(p["tpi"] < -50) & ~np.isin(p["ids"], ["VSMAD", "SLFFLU"]),
    )
    for k, x in models.items():
        for label, mask in groups.items():
            summaries.append(
                dict(
                    year=year,
                    method=k,
                    group=label,
                    sites=mask.sum(),
                    **speed_metrics(y[:, mask], x[:, mask]),
                )
            )
        for j, s in enumerate(p["ids"]):
            sites.append(
                dict(
                    year=year,
                    method=k,
                    site=s,
                    tpi=p["tpi"][j],
                    **speed_metrics(y[:, [j]], x[:, [j]]),
                )
            )

    def full(x):
        a = np.full((8784 if year == 2020 else 8760, len(e)), np.nan)
        ix = (p["ending"] - np.datetime64(f"{year}-01-01T01")) // HOUR
        a[ix] = x
        return a

    for k, control in [
        ("blend_native", "point_blend"),
        ("blend_native", "blend_coarse"),
        ("blend_native", "blend_static"),
        ("adjusted", "directional"),
    ]:
        changes.append(
            paired_changes(full(y), full(models[k]), full(models[control]), e, n, seed=year).assign(
                year=year, trial=k, control=control
            )
        )
    return pd.DataFrame(summaries), pd.DataFrame(sites), pd.concat(changes)


def run(h, mode):
    dev, source, coarse, e, n = development(h)
    parts = []
    for year in {"development": (2020,), "transfer": (2019, 2023)}[mode]:
        p, flow = (dev, source) if year == 2020 else transfer(h, year, dev)
        out = estimate(dev, source, coarse, year, p["ending"], p["rea"], flow)
        parts.append(score(year, p, out, e, n))
    for key, frames in zip(
        ("scores", "stations", "changes"), zip(*parts, strict=True), strict=True
    ):
        a = pd.concat(frames)
        a.to_csv(key + ".csv", index=False, mode="x")
        if key == "scores":
            print(
                a[(a.group == "all") & ~a.method.isin(["rea", "mlwind"])][
                    ["year", "method", "mae", "mean_error", "hits", "false"]
                ]
                .round(4)
                .to_string(index=False)
            )


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
