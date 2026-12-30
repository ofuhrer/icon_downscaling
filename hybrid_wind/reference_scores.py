"""Compare the independent point baselines with each other and with the seasonal pilots."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .annual import join, paired_changes
from .daily import sealed
from .day_sampling import sampling_table
from .dense_score import speed_metrics
from .holdout import MODEL, SOURCE
from .holdout_score import assemble, score
from .interval_transfer import evaluate
from .point_year import PLANS, compare, pilot, selection
from .produce import digest
from .replay import save


def checked(root, inputs, folder, mode, epoch=2019):
    plan = root / f"hybrid/quality-reserved-747e56d/plan-{epoch}.npz"
    if digest(plan) != PLANS[epoch] or not inputs.with_suffix(".npz.ready").is_file():
        raise ValueError("wrong plan or unsealed inputs")
    src = (folder / "sources").read_text().splitlines()
    if src[2:] != [digest(inputs), mode]:
        raise ValueError("wrong station run")
    if epoch == 2023 and src[:3] != [
        "1cd662cd2b8c32c5fd57aab5cf114ee4435aba6a",
        "0294a983bcd7077d8f5ca605cce19d2755deed83",
        "5a88b1b52cfc4331de0d669b2ab2b0e520d6161a1a9eb3abb23f802ae9ad4514",
    ]:
        raise ValueError("unreviewed replication source")
    with np.load(plan) as p, np.load(inputs) as x, np.load(sealed(folder, "sample")) as sample:
        rows = np.concatenate(selection(p["ending_utc"], mode, epoch))
        if mode == "year":
            np.testing.assert_array_equal(rows, np.flatnonzero(p["margin"]))
        for a in [x, sample]:
            np.testing.assert_array_equal(a["ids"], p["ids"])
            if a["plan_sha"] != PLANS[epoch]:
                raise ValueError("different evaluation split")
        if sample["inputs"] != src[2] or sample["model_sha"] != MODEL:
            raise ValueError("wrong point model")
        np.testing.assert_array_equal(x["ending_utc"], p["ending_utc"])
        np.testing.assert_array_equal(sample["ending_utc"], p["ending_utc"][rows])
        np.testing.assert_array_equal(sample["dated_count"], np.isfinite(x["y"][rows]).sum(1))
        np.testing.assert_array_equal(sample["buffered_count"], p["count"][rows])
        good = p["good"][rows]
        if not p["margin"][rows].all() or not np.isfinite(sample["obs"][good]).all():
            raise ValueError("missing observations or invalid time")
        data = dict(sample)
        for k in ["mlwind", "observed", "dated", "buffered", "station_rea", "lower", "upper"]:
            if data[k].shape != good.shape or not np.isfinite(data[k]).all():
                raise ValueError(f"incomplete reference {k}")
    return data, plan, good


def point_methods(data):
    out = {k: data[k] for k in ("station_rea", "mlwind", "observed", "dated", "buffered")}
    for name in ("mlwind", "dated", "buffered"):
        out[name + "_blend"] = 0.75 * out[name] + 0.25 * out["station_rea"]
    return out


def point_table(data, good, groups):
    obs = np.where(good, data["obs"].astype(float), np.nan)
    rows = []
    for name, subset in groups.items():
        mask = subset & good.any(0)
        if not mask.any():
            raise ValueError("no usable station in group")
        for k, v in point_methods(data).items():
            rows.append(
                dict(
                    group=name,
                    method=k,
                    sites=mask.sum(),
                    **speed_metrics(obs[:, mask], v[:, mask]),
                )
            )
    frame = pd.DataFrame(rows)
    frame.to_csv("point_metrics.csv", index=False, mode="x")
    print(frame[frame.group == "all"].round(4).to_string(index=False))
    return obs


def quarter(root, inputs, folder, manifest):
    files = pd.read_csv(manifest)
    if list(files) != ["sample", "vectors"] or len(files) != 5:
        raise ValueError("need four quarterly days plus the separate December control")
    pairs = [(Path(a), Path(b)) for a, b in files.itertuples(index=False, name=None)]
    pilot(folder, [s for s, _ in pairs])
    points, plan, good = checked(root, inputs, folder, "pilot")
    days = []
    for i, (s, v) in enumerate(pairs):
        d = assemble(root, plan, s, v)
        rows = slice(i * 24, (i + 1) * 24)
        np.testing.assert_array_equal(d["ending_utc"], points["ending_utc"][rows])
        if d["source"] != SOURCE:
            raise ValueError("wrong gridded solver")
        if i < 4:
            days.append(d)
    a = join(days, points["ending_utc"][:96], good[:96])
    save(Path("quarter.npz"), **a)
    score(a)
    groups = {
        "all": np.ones(len(a["ids"]), bool),
        "high": a["tpi"] > 50,
        "valley": a["tpi"] < -50,
        "10m": a["ground_all"],
    }
    # The two kinds of weather inputs and terrain sampling differ even
    # when the same dated station observations condition both predictions.
    data = {
        k: points[k][:96] for k in ("mlwind", "observed", "dated", "buffered", "station_rea", "obs")
    }
    point_table(data, good[:96], groups)
    daily = []
    for d in days:
        date = str((d["ending_utc"][0] - np.timedelta64(1, "h")).astype("datetime64[D]"))
        ix = np.isfinite(d["obs"]).any(0)
        for k in ("mlwind", "point_blend", "gp", "rea", "blend", "hybrid"):
            daily.append(
                dict(
                    date=date,
                    method=k,
                    sites=ix.sum(),
                    **speed_metrics(d["obs"][:, ix], d[k][:, ix]),
                )
            )
    pd.DataFrame(daily).to_csv("by_day.csv", mode="x", index=False)


def calendar_days(values, epoch):
    """Keep full UTC day blocks in the bootstrap. Excluded hours carry no data."""
    if epoch == 2019 and len(values) == 8760:
        return values
    if epoch != 2023 or len(values) != 8758:
        raise ValueError("wrong retained hours")
    return np.pad(values.astype(float), ((0, 2), (0, 0)), constant_values=np.nan)


def year(root, inputs, folder, short, epoch=2019):
    data, plan, good = checked(root, inputs, folder, "year", epoch)
    pilot_data, _, _ = checked(root, inputs, short, "pilot", epoch)
    if (short / "sources").read_text().splitlines()[:3] != (
        folder / "sources"
    ).read_text().splitlines()[:3]:
        raise ValueError("changed point configuration")
    compare(data, pilot_data)
    with np.load(plan) as p:
        groups = {
            "all": np.ones(len(p["ids"]), bool),
            "annual90": p["annual"],
            "monthly90": p["balanced"],
            "high": data["tpi"] > 50,
            "valley": data["tpi"] < -50,
            "10m": p["ground"],
        }
    obs = point_table(data, good, groups)
    print(
        "reports",
        [
            (k, data[k].min(), data[k].max())
            for k in ("point_count", "dated_count", "buffered_count")
        ],
        "different contemporaneous values",
        data["different"].sum(),
    )
    means = dict(
        site=data["ids"],
        hours=good.sum(0),
        annual90=groups["annual90"],
        monthly90=groups["monthly90"],
        ground=groups["10m"],
        tpi=data["tpi"],
        obs=np.nanmean(obs, 0),
    )
    methods = point_methods(data)
    for k, v in methods.items():
        means[k] = np.nanmean(np.where(good, v, np.nan), axis=0, dtype="f8")
    pd.DataFrame(means).to_csv("station_means.csv", index=False, mode="x")
    rows = []
    for trial, base in [
        ("observed", "mlwind"),
        ("dated", "observed"),
        ("buffered", "dated"),
        ("mlwind_blend", "mlwind"),
        ("dated_blend", "dated"),
        ("dated_blend", "mlwind_blend"),
    ]:
        rows.append(
            paired_changes(
                calendar_days(obs, epoch),
                calendar_days(methods[trial], epoch),
                calendar_days(methods[base], epoch),
                data["e"],
                data["n"],
                seed=epoch,
            ).assign(
                trial=trial, base=base
            )
        )
    pd.concat(rows).to_csv("changes.csv", index=False, mode="x")
    metrics = []
    for name, sites in groups.items():
        use = good & sites
        metrics.append(
            dict(group=name, **evaluate(obs[use], data["lower"][use], data["upper"][use]))
        )
    pd.DataFrame(metrics).to_csv("dated_intervals.csv", index=False, mode="x")
    if epoch != 2019:
        return
    # Fixed comparison for the sampling check. No hybrid forecasts are imputed.
    mask = groups["monthly90"]
    sampling_table(
        data["ending_utc"], obs[:, mask], methods["dated_blend"][:, mask], methods["dated"][:, mask]
    ).to_csv("sampling.csv", index=False, mode="x")


if __name__ == "__main__":
    if sys.argv[1] == "replica":
        year(*map(Path, sys.argv[2:]), epoch=2023)
    else:
        {"quarter": quarter, "year": year}[sys.argv[1]](*map(Path, sys.argv[2:]))
