"""Recheck the archived storm before scoring the subsequent live directional forecast."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional_grid_score import paired_daily
from .corridor_check import assess
from .corridor_compare import paired_points
from .corridor_stream_sites import NEW, PAIR
from .corridor_window_score import STORM_PAIRS, read
from .daily import sealed
from .dense_score import speed_metrics
from .holdout import MODEL
from .point_year import PLANS
from .interval_transfer import evaluate
from .produce import digest
from .vector_control import controls
from .conditional_transfer import CASES


def observations(root, day):
    year = int(day[:4])
    _, source, point_sha, archive, vector_sha = CASES[year]
    plan = root / f"quality-reserved-747e56d/plan-{year}.npz"
    point = sealed(root / source, "sample")
    vectors = root / archive / "vector_year.npz"
    if tuple(map(digest, (plan, point, vectors))) != (PLANS[year], point_sha, vector_sha):
        raise ValueError("unverified independent station inputs")
    ends = np.datetime64(day, "h") + np.arange(1, 25)
    with np.load(plan) as p, np.load(point) as g, np.load(vectors) as v:
        ix = np.searchsorted(p["ending_utc"], ends)
        if ix[-1] >= len(p["ending_utc"]) or not p["margin"][ix].all():
            raise ValueError("outside the reserved hours")
        for a in (p, g, v):
            np.testing.assert_array_equal(a["ending_utc"][ix], ends)
        smn = p["smn"]
        good = p["good"][ix]
        np.testing.assert_array_equal(p["ids"], g["ids"])
        np.testing.assert_array_equal(p["ids"][smn], v["ids"])
        np.testing.assert_array_equal(good[:, smn], v["good"][ix])
        if (
            g["plan_sha"] != PLANS[year]
            or v["plan_sha"] != PLANS[year]
            or g["model_sha"] != MODEL
            or set(p["context"]) & set(g["excluded"])
        ):
            raise ValueError("unplanned time or overlapping split")
        d = {k: g[k] for k in ("ids", "excluded", "e", "n", "tpi")}
        measured = np.full((*good.shape, 3), np.nan)
        measured[:, smn] = v["measured"][ix]
        measured[~good] = np.nan
        obs = np.where(good, g["obs"][ix], np.nan)
        if not np.isfinite(obs[good]).all() or np.nanmax(abs(measured[:, :, 0] - obs)) > 0.051:
            raise ValueError("missing or conflicting station speeds")
        ml = g["mlwind"][ix]
        d.update(
            obs=obs,
            mlwind=ml,
            point_blend=0.75 * ml + 0.25 * g["station_rea"][ix],
            measured=measured,
            ending_utc=ends,
            ground=p["ground"],
            counts=g["dated_count"][ix],
        )
        return d


def reference_check(root, d, s):
    file = root / "series-6035782-d87bc69/paired.npz"
    if digest(file) != STORM_PAIRS:
        raise ValueError("incorrect storm station archive")
    with np.load(file) as r:
        for k in ("obs", "measured", "mlwind", "point_blend", "ids", "ending_utc", "tpi"):
            np.testing.assert_array_equal(d[k], r[k])
        for k, key in [("raw", "rea"), ("u", "rea_u"), ("v", "rea_v")]:
            np.testing.assert_array_equal(s[k], r[key])
        np.testing.assert_allclose(s["gp"], r["gp"], atol=2e-5, rtol=0)
        print("max GP reconstruction error", abs(s["gp"] - r["gp"]).max())
    _, _, _, sample, evidence, _ = read(root, root / "corridor-6036131")
    for j, k in enumerate(["speed", "u", "v"]):
        np.testing.assert_array_equal(s["wind"][:, j], sample["trial_" + k])
    np.testing.assert_array_equal(s["targets"][:, 0], sample["speed"])
    np.testing.assert_array_equal(s["targets"][:, 1], sample["conditional"])
    np.testing.assert_array_equal(s["limits"], evidence["bounds"])


def scores(d, s, day):
    obs = d["obs"]
    measured = d["measured"]
    u, v = measured[:, :, 1], measured[:, :, 2]
    pred = {"trial": tuple(np.moveaxis(s["wind"], 1, 0)), "rea": (s["raw"], s["u"], s["v"])}
    for name, central in (("blend", s["gp"]), ("corrected_blend", s["targets"][:, 1])):
        speed = 0.75 * central + 0.25 * s["raw"]
        pred[name] = (speed, *controls(speed, s["u"], s["v"])["gp_speed"])
    pts = {k: d[k] for k in ("mlwind", "point_blend")}
    fields = {**{k: np.stack(vv, -1) for k, vv in pred.items()}, **pts}
    metrics = assess(day, "hourly", obs, measured, d["tpi"], fields)
    paired = paired_daily(d, obs, u, v, np.isfinite(u + v), pred)
    point = paired_points(d, pred["trial"][0], pts)
    valid = np.isfinite(obs)
    lo, hi = s["limits"]
    if np.any(lo > pred["trial"][0]) or np.any(hi < pred["trial"][0]):
        raise ValueError("interval and wind mismatch")
    high = d["tpi"] > 50
    valley = d["tpi"] < -50
    intervals = []
    for group, mask in (
        ("all", True),
        ("high", high),
        ("valley", valley),
        ("ground", d["ground"]),
        ("strong", obs > 8),
        ("strong_valley", (obs > 8) & valley),
    ):
        ok = valid & mask
        if ok.any():
            intervals.append(dict(day=day, group=group, **evaluate(obs[ok], lo[ok], hi[ok])))
    sites = []
    for j, site in enumerate(d["ids"]):
        if not valid[:, j].any():
            continue
        for name, values in fields.items():
            values = values[..., 0] if values.ndim == 3 else values
            sites.append(
                dict(
                    day=day,
                    site=site,
                    tpi=d["tpi"][j],
                    method=name,
                    **speed_metrics(obs[:, [j]], values[:, [j]]),
                )
            )
    return dict(
        scores=pd.DataFrame(metrics),
        pairs=pd.concat([paired, point]).assign(day=day),
        limits=pd.DataFrame(intervals),
        sites=pd.DataFrame(sites),
    )


def run(root, folder):
    output = []
    for day, pin in [("2019-01-09", PAIR), ("2019-01-10", NEW)]:
        with np.load(sealed(folder, day)) as f:
            s = dict(f)
        if (s["revision"], s["manifest"]) != pin:
            raise ValueError("unexpected forecast or replay")
        d = observations(root, day)
        for k in ("ids", "e", "n", "excluded", "counts", "ending_utc"):
            np.testing.assert_array_equal(s[k], d[k])
        if day == "2019-01-09":
            reference_check(root, d, s)
        rows = scores(d, s, day)
        print(
            day,
            "reporting speed and vector sites",
            np.isfinite(d["obs"]).any(0).sum(),
            np.isfinite(d["measured"][:, :, 1]).any(0).sum(),
        )
        output.append(rows)
    for k in output[0]:
        pd.concat([row[k] for row in output]).to_csv(k + ".csv", mode="x", index=False)


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
