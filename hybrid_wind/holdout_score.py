"""Verify prediction provenance, then evaluate paired station observations."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .daily import sealed
from .dense_score import reported, speed_metrics
from .holdout import MODEL, SOURCE
from .interval_transfer import evaluate
from .point_year import PLANS
from .produce import digest
from .replay import save
from .score_directions import angle_error
from .vector_control import controls
from .vector_reference import POINT23, conflicts, month_data

VECTORS23 = "2ce7e69d586e21e9376ed3dd5b3375c69cb60a879fd8c73e4bb2b17a3dc8092b"


def check_replication(d, good, point, wind):
    """Require the January start and reproduce the independent station controls."""
    n = len(d["ending_utc"])
    if n not in (2, 24) or d["source"] != SOURCE or d["model_sha"] != MODEL:
        raise ValueError("unexpected replication run")
    ends = np.datetime64("2023-01-01T01") + np.arange(n)
    for sample in (d, point, wind):
        if sample["plan_sha"] != PLANS[2023]:
            raise ValueError("unexpected replication plan")
        np.testing.assert_array_equal(sample["ending_utc"][:n], ends)
    np.testing.assert_array_equal(d["observations_sha"], wind["month_sha"][0])
    np.testing.assert_array_equal(d["ids"][d["smn"]], wind["ids"])
    np.testing.assert_array_equal(good[:, d["smn"]], wind["good"][:n])
    np.testing.assert_array_equal(d["measured"][:, d["smn"]], wind["measured"][:n])
    for key in ("ids", "excluded", "e", "n", "tpi"):
        np.testing.assert_array_equal(d[key], point[key])
    for key in ("mlwind", "station_rea", "point_count"):
        np.testing.assert_array_equal(d[key], point[key][:n])
    np.testing.assert_array_equal(d["context_count"], point["dated_count"][:n])
    np.testing.assert_array_equal(d["obs"], np.where(good, point["obs"][:n], np.nan))


def match(plan, sample):
    ids, ends = sample["ids"], sample["ending_utc"]
    np.testing.assert_array_equal(ids, plan["ids"])
    rows = np.searchsorted(plan["ending_utc"], ends)
    np.testing.assert_array_equal(plan["ending_utc"][rows], ends)
    if not plan["margin"][rows].all() or not (np.diff(rows) == 1).all():
        raise ValueError("invalid evaluation period")
    if np.any(plan["good"][rows] & ~np.isfinite(sample["obs"])):
        raise ValueError("missing expected station reports")
    return plan["good"][rows]


def assemble(root, plan, folder, vectors):
    h = root / "hybrid"
    with np.load(plan) as p, np.load(sealed(folder, "sample")) as s:
        ends = pd.DatetimeIndex(s["ending_utc"])
        start = ends[0] - pd.Timedelta(hours=1)
        month = h / "calendar-0494f83/months" / start.strftime("%Y-%m.npz")
        model = h / "portable-be2fa5e/frozen.npz"
        if s["station_sha"] != digest(month) or s["model_sha"] != digest(model):
            raise ValueError("unexpected monthly package or frozen GP")
        with np.load(month) as m:
            np.testing.assert_array_equal(p["context"], m["ids"])
            np.testing.assert_array_equal(m["excluded"], s["excluded"])
            if set(m["ids"]) & set(m["excluded"]):
                raise ValueError("station leak")
            ix = np.searchsorted(m["ending_utc"], s["ending_utc"])
            np.testing.assert_array_equal(m["ending_utc"][ix], s["ending_utc"])
            np.testing.assert_array_equal(np.isfinite(m["y"][ix]).sum(1), s["context_count"])
        good = match(p, s)
        smn = p["smn"]
        if (vectors / "sample.npz").exists():
            if digest(plan) != PLANS.get(start.year):
                raise ValueError("monthly observations require the matching verification plan")
            wind, obs_sha = month_data(vectors, start.month, s["ids"][smn], start.year)
            hours = np.searchsorted(wind["ending_utc"], s["ending_utc"])
            np.testing.assert_array_equal(wind["ending_utc"][hours], s["ending_utc"])
            measurements = wind["measured"][hours]
            np.testing.assert_array_equal(wind["speed"][hours], s["station_rea"][:, smn])
            bad = conflicts(
                s["ids"][smn], s["ending_utc"], good[:, smn], measurements, s["obs"][:, smn]
            )
            measurements[bad] = np.nan
        else:
            measurements = reported(vectors, s["ids"][smn], ends)
            obs_sha = digest(vectors / ends[-1].strftime("%Y%m%dT%H.csv"))
        measured = np.full((*good.shape, 3), np.nan)
        measured[:, smn] = measurements
        measured[~good] = np.nan
        diff = abs(measured[:, :, 0] - s["obs"])
        if not np.isfinite(diff).any() or np.nanmax(diff) > 0.051:
            raise ValueError("ten-minute reports inconsistent with corrected means")
        print(
            "six-sample means vs corrected hourly reports", np.isfinite(diff).sum(), np.nanmax(diff)
        )
        data = dict(s)
        data.update(
            obs=np.where(good, s["obs"], np.nan),
            measured=measured,
            smn=smn,
            ground=p["ground"] & smn,
            ground_all=p["ground"],
            plan_sha=digest(plan),
            observations_sha=obs_sha,
            blend=0.75 * s["gp"] + 0.25 * s["rea"],
            point_blend=0.75 * s["mlwind"] + 0.25 * s["station_rea"],
        )
        if start.year == 2023:
            points = sealed(h / "point_year-6034530", "sample")
            archive = h / "vectors-replay-2023-fa20355/vector_year.npz"
            if digest(points) != POINT23 or digest(archive) != VECTORS23:
                raise ValueError("wrong annual controls for 2023")
            with np.load(points) as annual, np.load(archive) as vectors23:
                check_replication(data, good, annual, vectors23)
            print("verified 2023 annual point and vector controls")
        return data


def check_control(d, reference):
    with np.load(reference / "paired.npz") as a:
        for k in (
            "ids",
            "ending_utc",
            "ground",
            "smn",
            "obs",
            "tpi",
            "station_rea",
            "gp",
            "rea",
            "hybrid",
            "hybrid_u",
            "hybrid_v",
            "measured",
            "product_sha",
            "posterior_sha",
        ):
            np.testing.assert_array_equal(d[k], a[k])
        np.testing.assert_allclose(d["mlwind"], a["mlwind"], rtol=0, atol=1e-3)
        print("point GP max difference", abs(d["mlwind"] - a["mlwind"]).max())


def score(d):
    y = d["obs"]
    speed, u, v = np.moveaxis(d["measured"], -1, 0)
    vectors = controls(d["gp"], d["rea_u"], d["rea_v"])
    vectors["hybrid"] = d["hybrid_u"], d["hybrid_v"]
    if "hicar" in d:
        vectors["hicar"] = d["hicar_u"], d["hicar_v"]
    common = np.isfinite(u + v)
    directional = common & (np.hypot(u, v) > 1e-6)
    for x, q in vectors.values():
        if not np.isfinite(x + q).all():
            raise ValueError("nonfinite model winds")
        directional &= np.hypot(x, q) > 1e-6
    rows, vr, unc = [], [], []
    for group, subset in [
        ("all", np.ones(len(d["ids"]), bool)),
        ("high", d["tpi"] > 50),
        ("valley", d["tpi"] < -50),
        ("10m", d["ground_all"]),
        ("smn_10m", d["ground"]),
    ]:
        ix = subset & np.isfinite(y).any(0)
        if not ix.any():
            continue
        methods = ["mlwind", "station_rea", "point_blend", "rea", "gp", "blend", "hybrid"]
        if "hicar" in d:
            methods.append("hicar")
        for name in methods:
            rows.append(
                dict(
                    group=group,
                    method=name,
                    sites=ix.sum(),
                    **speed_metrics(y[:, ix], d[name][:, ix]),
                )
            )
        pairs = np.isfinite(y) & ix
        widths = d["loo_factor"][:, None] * (d["upper"] - d["lower"]) * 0.5
        for name, lo, hi in [
            ("gp", d["lower"], d["upper"]),
            ("hybrid_loo", d["hybrid"] - widths, d["hybrid"] + widths),
        ]:
            unc.append(
                dict(
                    group=group, method=name, **evaluate(y[pairs], lo[pairs].clip(min=0), hi[pairs])
                )
            )
        use = common & ix
        if not use.any():
            continue
        for name, (x, q) in vectors.items():
            distance = np.hypot(x - u, q - v)[use]
            r = dict(
                group=group,
                method=name,
                n=use.sum(),
                vector_mae=distance.mean(),
                vector_rmse=np.sqrt((distance**2).mean()),
            )
            for cutoff in [1, 2.5]:
                ok = directional & ix & (speed >= cutoff)
                r[f"n_{cutoff}"] = ok.sum()
                r[f"degrees_{cutoff}"] = (
                    angle_error(x[ok], q[ok], u[ok], v[ok]).mean() if ok.any() else np.nan
                )
            vr.append(r)
    for filename, items in [("speed", rows), ("vectors", vr), ("intervals", unc)]:
        frame = pd.DataFrame(items)
        frame.to_csv(filename + ".csv", mode="x", index=False)
        print(frame[frame.group == "all"].round(4).to_string(index=False))


def run(root, plan, folder, vectors, reference=None):
    data = assemble(root, plan, folder, vectors)
    if reference:
        check_control(data, reference)
    save(Path("paired.npz"), **data)
    score(data)


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
