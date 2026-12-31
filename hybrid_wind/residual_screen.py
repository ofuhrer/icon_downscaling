"""Screen a bounded, station-supported release of the downward increment in 2020 only."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist

from .daily import sealed
from .dense_score import speed_metrics
from .grid_spread import CASES, context
from .holdout import MODEL, SOURCE
from .portable import Frozen
from .produce import digest
from .relaxation import rescale
from .replay import save
from .retain_holdout import HICAR
from .stage_score import align, crossings

REFERENCES = {
    "febdaily-fe5b925": "b9d220abb47488ad1f2cc1a80badb4a980b5a1b6e09cdb3ec051ea5a6ba4ebd2",
    "juldaily-be8b520": "09f8dfd32de058c862fa8921fc38d173619877613a99c4cea7877c778b9f7bc9",
}


def evidence(sites, targets, errors):
    """Gaussian weights in LV95 and 2 km TPI. Four zero-residual pseudo-reports."""
    if (
        sites.shape != (len(errors), 3)
        or targets.ndim != 2
        or targets.shape[1] != 3
        or not np.isfinite(sites).all()
        or not np.isfinite(targets).all()
        or not np.isfinite(errors).all()
        or not len(errors)
    ):
        raise ValueError("invalid neighbourhood")
    scales = np.array([30000.0, 30000.0, 100.0])
    weights = np.exp(-0.5 * cdist(targets / scales, sites / scales, "sqeuclidean"))
    return (weights @ np.clip(errors, -4, 4)) / (weights.sum(1) + 4)


def fraction(background, target, residual):
    """Preserve the GP update unless stronger flow is supported by local residuals."""
    if not (
        background.shape == target.shape == residual.shape
        and np.isfinite(background + target + residual).all()
    ):
        raise ValueError("unaligned or missing speed")
    gap = background - target
    taper = np.clip((background - 6) / 4, 0, 1)
    reduction = np.divide(residual, gap, out=np.zeros_like(gap, float), where=gap > 0)
    return 0.75 - taper * np.clip(reduction, 0, 0.25)


def trial(h, gp, trace, case, pilot):
    cycle, _, sha, name = case
    path = h / name / "paired.npz"
    source = h / "inputs-spread" / f"cycle-{cycle}"
    meta = (source / "sources").read_text().splitlines()
    weather = source / "sample.npz"
    station = h / "calendar-0494f83/months" / (meta[2][:7] + ".npz")
    if (
        digest(path) != REFERENCES[name]
        or digest(weather) != sha
        or not weather.with_suffix(".npz.ready").is_file()
        or meta != [SOURCE, HICAR, meta[2], "24", digest(station), MODEL]
    ):
        raise ValueError("wrong development inputs")
    with np.load(path) as d, np.load(weather) as w, np.load(station) as s:
        if set(s["ids"]) & set(d["ids"]) or not set(d["ids"]) <= set(s["excluded"]):
            raise ValueError("station leakage")
        if d["model_sha"] != MODEL or d["station_sha"] != digest(station):
            raise ValueError("wrong GP or station package")
        wind = align(trace, d)
        x, y = context(gp, s, w, d["ending_utc"])
        np.testing.assert_array_equal(d["context_count"], np.isfinite(y).sum(1))
        sites = np.column_stack((s["x"], s["north"], s["TOPO_TPI_2000M"]))
        points = np.column_stack((d["e"], d["n"], d["tpi"]))
        ix = np.array([1]) if pilot else np.arange(24)
        signals = []
        for i in ix:
            good = np.isfinite(y[i])
            pred, _, _ = gp.leave_one_out(x[i], y[i])
            if pilot:
                for j in (0, len(pred) // 2, len(pred) - 1):
                    row = np.flatnonzero(good)[j]
                    held = y[i].copy()
                    held[row] = np.nan
                    exact = gp.predict(gp.condition(x[i], held, "observed"), x[i, row : row + 1])[0]
                    np.testing.assert_allclose(pred[j], exact[0], atol=1e-5, rtol=0)
            signals.append(evidence(sites[good], points, y[i, good] - pred))
        signal = np.stack(signals)
        initial, adjusted = wind["initial"][ix], wind["adjusted"][ix]
        weight = fraction(initial[..., 0], d["gp"][ix], signal)
        alt = rescale(initial, adjusted, weight)
        if pilot:
            save(Path("pilot.npz"), signal=signal, weight=weight, trial=alt, ids=d["ids"])
            print("direct station deletions matched", weight.min(), weight.max())
            return []
        if name == "febdaily-fe5b925":
            with np.load("pilot.npz") as previous:
                np.testing.assert_array_equal(d["ids"], previous["ids"])
                for k, arr in [("signal", signal), ("weight", weight), ("trial", alt)]:
                    np.testing.assert_array_equal(arr[1:2], previous[k])
        rows = []
        for group, mask in [
            ("all", np.ones(len(points), bool)),
            ("valley", d["tpi"] < -50),
            ("high", d["tpi"] > 50),
        ]:
            obs = d["obs"][:, mask]
            _, u, v = np.moveaxis(d["measured"][:, mask], -1, 0)
            for label, result in [("frozen", adjusted), ("local", alt)]:
                speed, a, b = np.moveaxis(result[:, mask], -1, 0)
                strong = obs > 8
                rows.append(
                    dict(
                        day=meta[2],
                        group=group,
                        method=label,
                        **speed_metrics(obs, speed),
                        **crossings(obs, adjusted[:, mask, 0], speed),
                        strong_mae=abs(obs[strong] - speed[strong]).mean()
                        if strong.any()
                        else np.nan,
                        vector_mae=np.nanmean(np.hypot(u - a, v - b)),
                        changed=np.sum(np.isfinite(obs) & (speed != adjusted[:, mask, 0])),
                    )
                )
        return rows


def run(h, pilot):
    model = h / "portable-be2fa5e/frozen.npz"
    trace = sealed(h / "stages-6034400", "sample")
    if (
        digest(model) != MODEL
        or digest(trace) != "bca04020fd3414b12e179236f31f074e756855e757829357762e882b8868e9fd"
    ):
        raise ValueError("wrong model or trace")
    gp = Frozen(model)
    with np.load(trace) as s:
        rows = trial(h, gp, s, CASES[2], pilot)
        if not pilot:
            rows.extend(trial(h, gp, s, CASES[3], False))
            df = pd.DataFrame(rows)
            df.to_csv("residual.csv", index=False, mode="x")
            print(
                df[
                    [
                        "day",
                        "group",
                        "method",
                        "mae",
                        "strong_mae",
                        "vector_mae",
                        "hits",
                        "false",
                        "changed",
                    ]
                ]
                .round(4)
                .to_string(index=False)
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("h", type=Path)
    parser.add_argument("mode", choices=["pilot", "days"])
    args = parser.parse_args()
    run(args.h, args.mode == "pilot")
