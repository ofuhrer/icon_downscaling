"""Evaluate the same station hours before and after national balance, conditional on sampled dates."""

from datetime import datetime
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .corridor_stream_score import observations
from .daily import sealed
from .dense_score import speed_metrics
from .interval_transfer import evaluate
from .produce import bounded_target, digest
from .replay import save
from .score_directions import angle_error
from .score_pair import spatial_difference
from .season_read import CONTROL, source, ARCHIVED
from .season_sample import (
    CONTINUOUS,
    WINTER_WINDOWS,
    OPENING,
    WAVES,
    EXTENSION,
    EIGHT_MONTHS,
    MONTHLY,
    REPLICATION,
    REPLICA_BATCHES,
    REPLICA_INTERIM,
)
from .vector_control import controls
from .window_plan import request


def reference(h, day, point):
    d = observations(h, day)
    names, [(start, sha, counts)] = request(
        h, datetime.fromisoformat(day), 1, replication=day in REPLICATION, opening=day in OPENING
    )
    if start != day + "T00":
        raise ValueError("wrong date")
    np.testing.assert_array_equal(d["ids"], names.split(","))
    np.testing.assert_array_equal(d["counts"], np.array(counts.split(","), int))
    if np.any(np.diff(point["ending"]) != np.timedelta64(1, "h")):
        raise ValueError("unordered or incomplete point calendar")
    ix = np.searchsorted(point["ending"], d["ending_utc"])
    if ix[-1] >= len(point["ending"]):
        raise ValueError("point calendar truncated")
    np.testing.assert_array_equal(point["ending"][ix], d["ending_utc"])
    for k in ("ids", "tpi"):
        np.testing.assert_array_equal(point[k], d[k])
    for k in ("obs", "mlwind"):
        np.testing.assert_array_equal(point[k][ix], d[k])
    return d, sha, ix


def read(h, folder, day, point):
    pin = source(day)
    d, sha, ix = reference(h, day, point)
    src = sealed(folder, day)
    with np.load(src) as f, np.load(sealed(folder / "trace", day)) as t:
        if (
            t["site_sha"] != digest(src)
            or f["recipe"][1] != sha
            or (f["revision"], f["manifest"]) != pin
            or f["recipe"][-1] != pin[0]
        ):
            raise ValueError("wrong forecast or trace")
        for k in ("ids", "ending_utc", "counts", "e", "n", "excluded"):
            np.testing.assert_array_equal(f[k], d[k])
        np.testing.assert_array_equal(t["ids"], d["ids"])
        np.testing.assert_array_equal(t["ending_utc"], d["ending_utc"])
        raw = f["raw"]
        gp, center = np.moveaxis(f["targets"], 1, 0)
        np.testing.assert_allclose(t["scale"], 1, atol=1e-6, rtol=0)
        base = t["initial"][..., 0] * t["scale"]
        np.testing.assert_allclose(t["target"], bounded_target(base, gp, center), atol=1e-9, rtol=0)
        models = dict(
            rea=np.stack([raw, f["u"], f["v"]], -1),
            background=t["initial"],
            adjusted=t["adjusted"],
            projected=np.moveaxis(f["wind"], 1, -1),
        )
        for name, speed in [
            ("grid_blend", 0.75 * f["gp"] + 0.25 * raw),
            ("corrected_blend", 0.75 * center + 0.25 * raw),
        ]:
            models[name] = np.stack([speed, *controls(speed, f["u"], f["v"])["gp_speed"]], -1)
        speed = {k: v[..., 0] for k, v in models.items()}
        speed.update(
            mlwind=d["mlwind"],
            point_blend=d["point_blend"],
            directional_point=point["directional"][ix],
            directional_cell=center,
        )
        lo, hi = f["limits"]
        if (
            np.any(lo > speed["projected"])
            or np.any(hi < speed["projected"])
            or any(not np.isfinite(v).all() for v in [*models.values(), *speed.values(), lo, hi])
        ):
            raise ValueError("invalid forecasts or limits")
        return d, speed, models, lo, hi


def effects(y, before, after):
    """Separate hits lost or gained during projection, with a fixed observation mask."""
    if before.shape != y.shape or after.shape != y.shape or not np.isfinite(before + after).all():
        raise ValueError("misaligned projection")
    valid = np.isfinite(y)
    event = (y > 8) & valid
    drop = (before > 8) & (after <= 8)
    gain = (before <= 8) & (after > 8)
    delta = np.where(valid, after - before, np.nan)
    shift = np.nanmean(delta, axis=0)
    return dict(
        change=shift.mean(),
        absolute=np.nanmean(abs(delta), axis=0).mean(),
        mean_shift=abs(shift).mean(),
        largest=abs(shift).max(),
        lost_hits=(drop & event).sum(),
        new_hits=(gain & event).sum(),
        lost_false=(drop & valid & ~event).sum(),
        new_false=(gain & valid & ~event).sum(),
    )


def losses(y, measured, speed, models):
    mag, u, v = np.moveaxis(measured, -1, 0)
    score = dict(speed={k: abs(s - y) for k, s in speed.items()})
    score["vector"] = {k: np.hypot(w[..., 1] - u, w[..., 2] - v) for k, w in models.items()}
    good = np.isfinite(u + v + mag) & (np.hypot(u, v) > 1e-6)
    for w in models.values():
        good &= np.hypot(w[..., 1], w[..., 2]) > 1e-6
    for threshold in (1, 2.5):
        mask = good & (mag >= threshold)
        angle = {}
        for k, w in models.items():
            out = np.full(y.shape, np.nan)
            out[mask] = angle_error(u[mask], v[mask], w[..., 1][mask], w[..., 2][mask])
            angle[k] = out
        score[f"angle{threshold}"] = angle
    return score


def pair_scores(label, meta, values):
    rows = []
    for metric, models in values.items():
        ok = np.isfinite(models["projected"])
        use = ok.any(0)
        if use.sum() < 2:
            continue

        def avg(x):
            np.testing.assert_array_equal(np.isfinite(x), ok)
            return np.nanmean(x[:, use], 0)

        pred = avg(models["projected"])
        for k, a in models.items():
            if k == "projected":
                continue
            other = avg(a)
            changes = spatial_difference(
                meta["e"][use], meta["n"][use], np.zeros_like(pred), pred, other
            )
            rows.append(
                dict(
                    period=label,
                    metric=metric,
                    reference=k,
                    n=ok.sum(),
                    sites=use.sum(),
                    projected=pred.mean(),
                    control=other.mean(),
                    **changes,
                )
            )
    return rows


def stack(items, index):
    return {k: np.concatenate([item[index][k] for item in items]) for k in items[0][index]}


def point_series(h, year):
    path = h / f"corridor-transfer-8893511/predictions-{year}.npz"
    if digest(path) != PREDICTIONS[year]:
        raise ValueError("changed annual point series")
    with np.load(path) as file:
        return {k: file[k] for k in ("ending", "obs", "ids", "mlwind", "directional", "tpi")}


def run(h, folder, mode):
    days = {
        **CONTINUOUS,
        **WINTER_WINDOWS,
        "ten": CONTINUOUS["week"] + tuple(sorted(ARCHIVED)),
        "pilot": (CONTROL,),
        "first": WAVES[0],
        "second": WAVES[1],
        "both": WAVES[0] + WAVES[1],
        **{f"batch{i}": dates for i, dates in enumerate(EXTENSION, 1)},
        "eight_months": EIGHT_MONTHS,
        "monthly": MONTHLY,
        "replica_pilot": (min(REPLICATION),),
        **{f"replica_batch{i}": batch for i, batch in enumerate(REPLICA_BATCHES, 1)},
        "replica_eight": REPLICA_BATCHES[0] + REPLICA_BATCHES[1],
        "replica_sixteen": REPLICA_INTERIM,
        "replica": REPLICATION,
    }[mode]
    if mode in CONTINUOUS or mode in WINTER_WINDOWS or mode == "ten":
        from .season_chain import verify

        verify(folder, days)
    (year,) = {int(day[:4]) for day in days}
    point = point_series(h, year)
    cases = {day: read(h, folder, day, point) for day in sorted(days)}
    meta = next(iter(cases.values()))[0]
    for d, *_ in cases.values():
        for k in ("ids", "e", "n", "ground", "tpi"):
            np.testing.assert_array_equal(d[k], meta[k])
    results = {k: [] for k in ("scores", "pairs", "effects", "limits", "sites")}
    for label, items in [
        *((day, [case]) for day, case in cases.items()),
        ("sample", list(cases.values())),
    ]:
        y, measured = [np.concatenate([item[0][k] for item in items]) for k in ("obs", "measured")]
        speed, models = stack(items, 1), stack(items, 2)
        lo, hi = [np.concatenate([item[i] for item in items]) for i in (3, 4)]
        valid = np.isfinite(y)
        groups = dict(
            all=np.ones(len(meta["ids"]), bool),
            ground=meta["ground"],
            high=meta["tpi"] > 50,
            valley=meta["tpi"] < -50,
        )
        results["pairs"].extend(pair_scores(label, meta, losses(y, measured, speed, models)))
        for name, group in groups.items():
            use = valid.any(0) & group
            if not use.any():
                continue
            for method, value in speed.items():
                results["scores"].append(
                    dict(
                        period=label,
                        group=name,
                        sites=use.sum(),
                        method=method,
                        **speed_metrics(y[:, use], value[:, use]),
                    )
                )
            results["effects"].append(
                dict(
                    period=label,
                    group=name,
                    **effects(y[:, use], speed["adjusted"][:, use], speed["projected"][:, use]),
                )
            )
            for selection, ok in [("all", valid & use), ("strong", (y > 8) & use)]:
                if ok.any():
                    results["limits"].append(
                        dict(
                            period=label,
                            group=name,
                            selection=selection,
                            **evaluate(y[ok], lo[ok], hi[ok]),
                        )
                    )
        for i, site in enumerate(meta["ids"]):
            use = valid[:, i]
            if not use.any():
                continue
            means = {k: v[use, i].mean() for k, v in speed.items()}
            results["sites"].append(
                dict(
                    period=label,
                    site=site,
                    n=use.sum(),
                    obs=y[use, i].mean(),
                    year_obs=np.nanmean(point["obs"][:, i]),
                    year_point=point["directional"][np.isfinite(point["obs"][:, i]), i].mean(),
                    **means,
                )
            )
    for key, rows in results.items():
        frame = pd.DataFrame(rows)
        frame.to_csv(key + ".csv", index=False)
        if key in ("scores", "effects"):
            print(
                frame[(frame.period == "sample") & (frame.group == "all")]
                .round(5)
                .to_string(index=False)
            )
    ends = np.concatenate([item[0]["ending_utc"] for item in items])
    if (np.diff(ends) <= np.timedelta64(0, "h")).any():
        raise ValueError("repeated sample times")
    save(
        Path("sample.npz"),
        ending=ends,
        ids=meta["ids"],
        obs=y,
        measured=measured,
        lower=lo,
        upper=hi,
        **{k: v for k, v in speed.items() if k not in models},
        **models,
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
