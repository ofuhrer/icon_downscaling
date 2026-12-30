"""Verify the independent ten-minute observation archive and score inexpensive vector controls."""

from pathlib import Path
import re
import sys

import numpy as np
import pandas as pd

from .daily import sealed
from .dense_score import reported
from .holdout import PLAN, MODEL
from .directions import span
from .point_year import PLANS
from .produce import digest
from .replay import save
from .score_directions import angle_error

COORD = "62ca26593b4ee72428c0e2ea2fdbc9e2140cdbef"
HICAR = "0294a983bcd7077d8f5ca605cce19d2755deed83"
POINT = "f8ef4244be5a5c1f11072c655e071361bde944b4c27ca693a4582343253cd869"


REPLICA = "3762101f861d2b1ee0ee90077fc4b449f0bbde0e"
POINT23 = "5a4071bea8f806437331fee03ee1253375c07ca6059318f4873cd4c66f4451d2"


def conflicts(ids, ends, eligible, measured, corrected):
    """Keep the hourly speed, quarantine only reviewed disagreements in the vector sample."""
    if np.any(eligible & ~np.isfinite(corrected)):
        raise ValueError("missing eligible speed")
    bad = eligible & (abs(measured[:, :, 0] - corrected) > 0.051)
    # Closing times in UTC. Recheck the mask if either observation archive changes.
    expected = np.zeros_like(bad)
    reviewed = {
        "GRE": [
            "02-03T21",
            "03-25T00",
            "03-27T00",
            "04-18T00",
            "04-23T00",
            "04-24T00",
            "05-04T00",
            "05-10T00",
            "06-05T00",
            "06-14T00",
        ]
    }
    for site, stamps in reviewed.items():
        times = np.array(["2019-" + s for s in stamps], dtype="datetime64[h]")
        expected |= np.isin(ends, times)[:, None] & (ids == site)
    if not np.array_equal(bad, expected):
        raise ValueError("unreviewed change to vector discrepancies")
    return bad


def month_data(folder, month, ids, year=2019):
    src = (folder / "sources").read_text().splitlines()
    source, tag = (COORD, str(month)) if year == 2019 else (REPLICA, f"{year}-{month}")
    if year not in PLANS or src[:4] != [source, HICAR, tag, ",".join(ids)]:
        raise ValueError("incorrect monthly vector source")
    path = sealed(folder, "sample")
    with np.load(path) as z:
        a = dict(z)
    if a["plan_sha"] != PLANS[year] or not re.fullmatch("[0-9a-f]{64}", str(a["csv_sha"])):
        raise ValueError("unexpected observation source")
    start, n = span(year, month)
    times = np.datetime64(start, "h") + np.arange(1, n + 1)
    np.testing.assert_array_equal(a["ending_utc"], times)
    np.testing.assert_array_equal(a["ids"], ids)
    counts = a["counts"]
    if (
        len(ids) != 19
        or a["sensor"].shape != ids.shape
        or len(set(a["sensor"])) != len(ids)
        or counts.shape != (n, len(ids))
        or counts.dtype.kind not in "iu"
        or np.any((counts < 0) | (counts > 6))
        or a["measured"].shape != (*counts.shape, 3)
        or not np.isnan(a["measured"][counts != 6]).all()
        or not np.isfinite(a["measured"][counts == 6]).all()
    ):
        raise ValueError("inconsistent ten-minute completeness")
    s, u, v = np.moveaxis(a["measured"], -1, 0)
    if (np.hypot(u, v) > s + 1.0e-10).any() or (s > 100).any():
        raise ValueError("invalid measured wind")
    for k in ("speed", "u", "v"):
        if a[k].shape != counts.shape or not np.isfinite(a[k]).all():
            raise ValueError("invalid station wind")
    np.testing.assert_allclose(np.hypot(a["u"], a["v"]), a["speed"], rtol=1e-6, atol=1e-6)
    return a, digest(path)


def compare_reports(test, reference):
    """Daily and monthly readers differ only in roundoff of rotated components."""
    np.testing.assert_array_equal(test[..., 0], reference[..., 0])
    np.testing.assert_allclose(test, reference, rtol=0, atol=1e-12)
    return np.nanmax(abs(test - reference))


def read_year(plan, points, months, pilots):
    year = 2019 if digest(plan) == PLAN else 2023
    point = POINT if year == 2019 else POINT23
    if digest(plan) != PLANS[year] or digest(sealed(points, "sample")) != point:
        raise ValueError("wrong plan or annual point replay")
    with np.load(plan) as p, np.load(points / "sample.npz") as a:
        if a["model_sha"] != MODEL or a["plan_sha"] != PLANS[year]:
            raise ValueError("invalid verification period or model")
        np.testing.assert_array_equal(a["ids"], p["ids"])
        mask, ends = p["smn"], p["ending_utc"][p["margin"]]
        np.testing.assert_array_equal(a["ending_utc"], ends)
        data = {k: a[k][mask] for k in ("ids", "e", "n", "tpi")}
        data.update(ground=p["ground"][mask], ending_utc=ends, good=p["good"][p["margin"]][:, mask])
        for key in ("station_rea", "obs", "mlwind", "dated", "buffered"):
            data[key] = a[key][:, mask]

    ids = data["ids"]
    monthly, hashes = zip(
        *(month_data(d, i, ids, year) for i, d in enumerate(months, 1)), strict=True
    )
    for m in monthly[1:]:
        np.testing.assert_array_equal(m["sensor"], monthly[0]["sensor"])
    for key in ("ending_utc", "speed", "measured", "counts", "u", "v"):
        value = np.concatenate([m[key] for m in monthly])
        if key in ("ending_utc", "speed"):
            np.testing.assert_array_equal(value, data["station_rea" if key == "speed" else key])
        else:
            data[key] = value
    data.update(month_sha=hashes, plan_sha=PLANS[year], point_sha=point)
    days = (
        ["2019-01-01", "2019-04-01", "2019-07-01", "2019-10-01", "2019-12-31"]
        if year == 2019
        else ["2023-01-01", "2023-12-31"]
    )
    for folder, day in zip(pilots, days, strict=True):
        use = (ends - np.timedelta64(1, "h")).astype("datetime64[D]") == np.datetime64(day)
        reference = reported(folder, ids, pd.DatetimeIndex(ends[use]))
        test = data["measured"][use]
        print(
            day, "matched", np.isfinite(reference[:, :, 0]).sum(), compare_reports(test, reference)
        )
    ok = data["good"]
    measured = data["measured"]
    measured[~ok] = np.nan
    diff = abs(measured[:, :, 0] - data["obs"])
    print(
        "available, paired, max difference, inconsistent",
        ok.sum(),
        np.isfinite(diff).sum(),
        np.nanmax(diff),
        (diff > 0.051).sum(),
    )
    if year == 2023:
        for i, j in np.argwhere(diff > 0.051)[:30]:
            print("review", ids[j], ends[i], measured[i, j, 0], data["obs"][i, j])
    bad = conflicts(ids, ends, ok, measured, data["obs"])
    data["conflict"] = bad
    data["excluded_vectors"] = measured[bad]
    measured[bad] = np.nan
    return data


def evaluate(d):
    from .annual import paired_changes
    from .reference_scores import calendar_days

    year = 2023 if d["plan_sha"] == PLANS[2023] else 2019

    s, x, y = np.moveaxis(d["measured"], -1, 0)
    common = np.isfinite(x + y)
    u, v = d["u"].astype(float), d["v"].astype(float)
    speed = np.hypot(u, v)
    if (speed < 1e-6).any():
        raise ValueError("undefined REA-L direction")
    models = {"rea": speed}
    for k in ("mlwind", "dated", "buffered"):
        models[k] = d[k]
        models[k + "_blend"] = 0.75 * d[k] + 0.25 * d["station_rea"]
    groups = {
        "all": np.ones(len(d["ids"]), bool),
        "high": d["tpi"] > 50,
        "valley": d["tpi"] < -50,
        "10m": d["ground"],
    }
    losses = {}
    rows = []
    for k, m in models.items():
        if not np.isfinite(m).all() or (m < 1e-6).any():
            raise ValueError("invalid point speed")
        a, b = u * (m / speed), v * (m / speed)
        loss = np.hypot(a - x, b - y)
        extra = d["excluded_vectors"]
        bad = d["conflict"]
        restored = np.hypot(a[bad] - extra[:, 1], b[bad] - extra[:, 2])
        losses[k] = loss
        for name, sites in groups.items():
            use = common & sites
            if not use.any() or not use[:, sites].any(0).all():
                raise ValueError("unobserved group or station")
            r = dict(
                group=name,
                method=k,
                sites=sites.sum(),
                n=use.sum(),
                vector_mae=loss[use].mean(),
                vector_rmse=np.sqrt((loss[use] ** 2).mean()),
                equal_site=np.nanmean(loss[:, sites], 0).mean(),
            )
            changed = np.broadcast_to(sites, bad.shape)[bad]
            r["with_conflicts"] = (loss[use].sum() + restored[changed].sum()) / (
                use.sum() + changed.sum()
            )
            for limit in (1, 2.5, 8):
                windy = use & (np.hypot(x, y) > 1e-6) & ((s >= limit) if limit < 8 else (s > limit))
                r[f"n_{limit}"] = windy.sum()
                if windy.any():
                    r[f"degrees_{limit}"] = angle_error(
                        a[windy], b[windy], x[windy], y[windy]
                    ).mean()
                    r[f"error_{limit}"] = loss[windy].mean()
            rows.append(r)
    table = pd.DataFrame(rows)
    table.to_csv("vector_controls.csv", index=False, mode="x")
    print(table[table.group == "all"].round(4).to_string(index=False))
    per_site = pd.DataFrame(
        dict(
            site=d["ids"],
            eligible=d["good"].sum(0),
            complete=(d["counts"] == 6).sum(0),
            conflict=d["conflict"].sum(0),
            paired=common.sum(0),
            ground=d["ground"],
            tpi=d["tpi"],
        )
    )
    for k, v in losses.items():
        per_site[k] = np.nanmean(v, 0)
    per_site.to_csv("vector_sites.csv", mode="x", index=False)
    # Taking zero as the target for non-negative distances reproduces mean vector error.
    # The annual speed statistic from this transform would be meaningless, so omit it.
    changes = []
    for k in models:
        if k == "rea":
            continue
        delta = paired_changes(
            calendar_days(np.where(common, 0.0, np.nan), year),
            calendar_days(losses[k], year),
            calendar_days(losses["rea"], year),
            d["e"],
            d["n"],
            seed=year,
        )
        changes.append(delta[delta.metric == "hourly_mae"].assign(method=k, metric="vector_mae"))
    pd.concat(changes).to_csv("vector_changes.csv", mode="x", index=False)


if __name__ == "__main__":
    plan, points, *folders = map(Path, sys.argv[1:])
    if len(folders) not in (14, 17):
        raise ValueError("provide twelve monthly folders and the daily controls in UTC order")
    a = read_year(plan, points, folders[:12], folders[12:])
    save(Path("vector_year.npz"), **a)
    evaluate(a)
