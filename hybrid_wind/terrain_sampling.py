"""Read 250 m winds at a mast using predicted point-to-centre contrasts."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .dense_score import speed_metrics
from .interval_transfer import evaluate
from .monthly_estimates import compare
from .monthly_vectors import INTERIM, prepare
from .season_budget import groups, read
from .season_sample import EIGHT_MONTHS, MONTHLY
from .season_score import losses, pair_scores
from .subcell import PATCH

CENTRES = "da835c56444b09accb5273b74bcfe9fc8e4662ff0273148464dd2176669cd1aa"


def ratio(point, cell, *, fixed):
    """Fixed uses the complete model series, irrespective of target reporting."""
    if (
        point.ndim != 2
        or point.shape != cell.shape
        or not len(point)
        or any(not np.isfinite(v).all() or (v < 0).any() for v in (point, cell))
    ):
        raise ValueError("invalid speed pair")
    if fixed:
        point, cell = (v.mean(0, dtype=float) for v in (point, cell))
    return (point.astype(float) + 0.5) / (cell.astype(float) + 0.5)


def sample_at_masts(wind, fixed, point, cell):
    if (
        wind.shape != (*point.shape, 3)
        or fixed.shape != point.shape[1:]
        or not np.isfinite(wind).all()
        or not np.isfinite(fixed).all()
        or (fixed <= 0).any()
    ):
        raise ValueError("misaligned mast sampling")
    return {
        "fixed": wind * fixed[:, None],
        "hourly": wind * ratio(point, cell, fixed=False)[..., None],
    }


def calibration(h, patch):
    p = read(h / "corridor-development-8893511/predictions-2020.npz", PREDICTIONS[2020])
    t = read(h / "scale-terrain-4d72946/year/terrain.npz", CENTRES)
    for k in ("ids", "ending"):
        np.testing.assert_array_equal(p[k], t[k])
    np.testing.assert_array_equal(p["ids"], patch["ids"])
    start = p["ending"] - np.timedelta64(1, "h")
    use = (start >= np.datetime64("2020-01-08")) & (start < np.datetime64("2020-12-31T22"))
    if use.sum() != 8590:
        raise ValueError("changed historical support")
    return ratio(p["gp"][use], t["centre"][use], fixed=True), p["tpi"]


def limits(s, factors, masks):
    """Test scaled endpoints, including coverage conditional on observed strong winds."""
    obs = s["obs"]
    lo, hi = s["lower"], s["upper"]
    centre = s["projected"][..., 0]
    if any(v.shape != obs.shape or not np.isfinite(v).all() for v in (lo, hi, centre)) or np.any(
        (lo < 0) | (lo > centre) | (hi < centre)
    ):
        raise ValueError("invalid original limits")
    rows = []
    for name, f in factors.items():
        if not np.isfinite(f).all() or (f <= 0).any() or f.shape not in (obs.shape, obs.shape[1:]):
            raise ValueError("invalid sampling factors")
        for group, use in masks.items():
            for selection, mask in [("all", np.isfinite(obs)), ("strong", obs > 8)]:
                ok = mask & use
                if ok.any():
                    rows.append(
                        dict(
                            method=name,
                            group=group,
                            selection=selection,
                            **evaluate(obs[ok], (lo * f)[ok], (hi * f)[ok]),
                        )
                    )
    return pd.DataFrame(rows)


def run(h, mode, sample=None, sha=None):
    patch = read(h / "terrain-6036595/patch.npz", PATCH)
    factor, tpi = calibration(h, patch)
    if mode == "pilot":
        cases = {"2019-01-09": None}
    elif mode in ("interim", "monthly"):
        key = "2019-partial" if mode == "interim" else "2019-monthly"
        cases = {
            key: read(Path(sample), INTERIM if mode == "interim" else sha),
            "2019-01-09": None,
            "2019-01-10": None,
            "2023-01-01": None,
        }
    else:
        raise ValueError("unknown period")
    scores, pairs = [], []
    pd.DataFrame(dict(site=patch["ids"], ratio=factor)).to_csv("ratios.csv", index=False)
    for day, s in cases.items():
        _, d, ground, models = prepare(h, day, s)
        np.testing.assert_array_equal(d["ids"], patch["ids"])
        if s is None:
            for k in ("e", "n"):
                np.testing.assert_array_equal(patch[k], d[k])
        extra = sample_at_masts(
            models["projected"], factor, models["point"][..., 0], models["cell"][..., 0]
        )
        models = {k: models[k] for k in ("projected", "point", "corrected_blend")} | extra
        if s is not None:
            p = read(h / "corridor-transfer-8893511/predictions-2019.npz", PREDICTIONS[2019])
            np.testing.assert_array_equal(p["tpi"], tpi)
            days = EIGHT_MONTHS if mode == "interim" else MONTHLY
            summary, sites = compare(p, s | extra, days, extra=tuple(extra))
            summary.to_csv("estimates.csv", index=False)
            sites.to_csv("stations.csv", index=False)
            hourly = ratio(s["directional_point"], s["directional_cell"], fixed=False)
            factors = dict(projected=np.ones_like(factor), fixed=factor, hourly=hourly)
            for k, f in factors.items():
                np.testing.assert_allclose(
                    s["projected"][..., 0] * f, models[k][..., 0], atol=1e-10, rtol=0
                )
            limits(s, factors, groups(tpi) | {"ground": ground}).to_csv("limits.csv", index=False)
        obs = d["obs"]
        speeds = {k: v[..., 0] for k, v in models.items()}
        error = losses(obs, d["measured"], speeds, models)
        np.testing.assert_allclose(
            error["angle1"]["fixed"], error["angle1"]["projected"], atol=1e-5
        )
        for name, mask in (groups(tpi) | {"ground": ground}).items():
            use = mask & np.isfinite(obs).any(0)
            meta = {k: patch[k][use] for k in ("e", "n")}
            sliced = {
                k: {key: v[:, use] for key, v in table.items()}
                for k, table in error.items()
                if k in ("speed", "vector")
            }
            pairs.extend(dict(group=name, **row) for row in pair_scores(day, meta, sliced))
            for method, speed in speeds.items():
                ve = sliced["vector"][method]
                vector_sites = np.isfinite(ve).any(0)
                scores.append(
                    dict(
                        period=day,
                        group=name,
                        method=method,
                        sites=use.sum(),
                        vector_sites=vector_sites.sum(),
                        vector=np.nanmean(ve[:, vector_sites], 0).mean()
                        if vector_sites.any()
                        else np.nan,
                        **speed_metrics(obs[:, use], speed[:, use]),
                    )
                )
    df = pd.DataFrame(scores)
    df.to_csv("scores.csv", index=False)
    pd.DataFrame(pairs).to_csv("pairs.csv", index=False)
    print(
        df[(df.group == "all") & df.method.isin(["projected", "fixed", "hourly"])]
        .round(4)
        .to_string(index=False)
    )
    if mode != "pilot":
        previous = pd.read_csv("../pilot/scores.csv")
        pd.testing.assert_frame_equal(
            df[df.period == "2019-01-09"].reset_index(drop=True), previous, atol=1e-10, rtol=0
        )


if __name__ == "__main__":
    run(Path(sys.argv[1]), *sys.argv[2:])
