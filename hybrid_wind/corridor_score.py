"""Blocked development and whole-year transfer for a direction-aware point correction."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd

from .additional_score import EXTRA, combine
from .annual import paired_changes
from .conditional import HOUR, blocks, correct
from .conditional_score import validate_training
from .conditional_transfer import CASES
from .corridor import VARIANTS, features, horizon, fit, predict
from .daily import sealed
from .dense_score import speed_metrics
from .exceedance import point_fields, verify
from .flow_inputs import FIELDS
from .mast_transfer import guard
from .network_spread import PLAN
from .point_year import PLANS
from .produce import digest
from .replay import save
from .strong_ranking import read, select_hours
from .valley_exposure import ARCHIVE, controls

FLOW = {
    2019: "d33ba1292a86dcb40a77af2385a2e45319186681150dcddc98cb80afacc5a333",
    2023: "7d899443369888760f6f3185aae7bb1b88aa463e390f3709729140e0b5751f23",
}


def geometry(grid, weather, cols):
    east, north = grid["e"], grid["n"]
    for axis in (east, north):
        np.testing.assert_array_equal(np.diff(axis), 250)
    if grid["dem"].shape != (len(north), len(east)):
        raise ValueError("misaligned DEM")
    x, y = [
        (weather["TOPO_" + name][0, cols] - axis[0]) / 250
        for name, axis in [("EASTING", east), ("NORTHING", north)]
    ]
    return (
        weather["TOPO_TPI_2000M"][0, cols],
        weather["TOPO_TPI_500M"][0, cols],
        weather["TOPO_DEM"][0, cols],
        horizon(grid["dem"], x, y),
    )


def setup(h, *, with_weather=False):
    development, gp = validate_training(h)
    source = h.parent / "sek2020/annual-context.npz"
    extra = h / "extra-689e7db/extra.npz"
    grid = h.parent / "sek2020/grid.npz"
    if (digest(source), digest(extra), digest(grid)) != (
        ARCHIVE["annual-context"],
        EXTRA,
        ARCHIVE["grid"],
    ):
        raise ValueError("unexpected calibration or terrain")
    with np.load(source) as a, np.load(extra) as b, np.load(grid) as g:
        ids = development["ids"]
        guard(ids, development["context"], b["ids"], a["ids"])
        train = np.r_[development["context"], b["ids"]]
        full = combine(development, b)
        when = development["ending"]
        rows = (when - np.datetime64("2020-01-01T01")) // HOUR
        np.testing.assert_array_equal(np.datetime64("2020-01-01T00") + a["t"][rows] * HOUR, when)
        index = pd.Index(np.r_[a["context"], a["ids"]])
        cols = index.get_indexer(np.r_[train, ids])
        if min(cols) < 0 or not (cols[: len(train)] < len(a["context"])).all():
            raise ValueError("unknown station")
        geo = geometry(g, a, cols)
        np.testing.assert_array_equal(geo[0][: len(train)], full["tpi"])
        weather = {k: a["NWP_" + k][np.ix_(rows, cols)] for k in FIELDS}
        y = a["y"][np.ix_(rows, cols[: len(train)])]
        obs, tpi, speed, _, _, raw, meta = point_fields(h, gp, 2020)
        np.testing.assert_array_equal(meta[0], ids)
        np.testing.assert_array_equal(meta[3][:-2], rows)
        np.testing.assert_array_equal(geo[0][len(train) :], tpi)
        np.testing.assert_array_equal(
            weather["WSPEED_10M_AV"], np.column_stack([full["raw"], raw[:-2]])
        )
        np.testing.assert_array_equal(np.isfinite(full["mean"]), np.isfinite(full["residual"]))
        if not np.isfinite(y[np.isfinite(full["mean"])]).all():
            raise ValueError("missing targets in development network")
        x = features(np.column_stack([full["mean"], speed[:-2]]), weather, *geo)
        result = (
            gp,
            ids,
            when,
            x[:, : len(train)],
            y,
            x[:, len(train) :],
            tuple(v[..., len(train) :] for v in geo),
        )
        return (*result, weather) if with_weather else result


def transfer(h, year, ids, geo, gp, *, with_weather=False):
    file = sealed(h / "flow-6035850", f"flow{year}")
    tables = h / "mast-transfer-93be8a6/tables.npz"
    if (
        digest(file) != FLOW[year]
        or digest(tables) != "95aa24bf8ea3ae9a7467542bab609df555064f6b7fe99363097aa4676ddb3e86"
    ):
        raise ValueError("changed transfer weather or expanded table")
    _, point, sha, *_ = CASES[year]
    with np.load(file) as f, np.load(sealed(h / point, "sample")) as p, np.load(tables) as t:
        if f["reference"] != sha or digest(h / point / "sample.npz") != sha:
            raise ValueError("wrong annual replay")
        for other in (p["ids"], f["ids"]):
            np.testing.assert_array_equal(ids, other)
        np.testing.assert_array_equal(p["ending_utc"], f["ending"])
        np.testing.assert_array_equal(p["station_rea"], f["WSPEED_10M_AV"])
        np.testing.assert_array_equal(p["tpi"], geo[0])
        mean = p["dated"]
        mu, sd = verify(gp, mean, p["lower"], p["upper"])
        calibrated = correct(t["expanded"], mean, p["station_rea"], geo[0], mu, sd)
        result = f["ending"], features(mean, f, *geo), gp.moments(*calibrated)[0]
        return (*result, {k: f[k] for k in FIELDS}) if with_weather else result


def score(h, year, ids, when, x, trial, expanded):
    obs, center, _, raw, tpi, sites = read(h, year)
    np.testing.assert_array_equal(ids, sites)
    np.testing.assert_array_equal(x[..., 1], raw)
    plan = h / (
        "quality-747e56d/plan-2020.npz"
        if year == 2020
        else f"quality-reserved-747e56d/plan-{year}.npz"
    )
    if digest(plan) != PLANS.get(year, PLAN):
        raise ValueError("unexpected year plan")
    with np.load(plan) as p:
        rows = np.searchsorted(p["ending_utc"], when)
        np.testing.assert_array_equal(p["ending_utc"][rows], when)
        np.testing.assert_array_equal(p["ids"], ids)
        np.testing.assert_array_equal(p["good"][rows], np.isfinite(obs))
        fields = controls(h, year, obs, raw, ids, p)
        groups = dict(
            all=np.ones(len(ids), bool), ground=p["ground"], high=tpi > 50, valley=tpi < -50
        )
    # The tree features use float32. Reconstruct each reference in its native precision.
    if year == 2020:
        with np.load(h / "network-width-1fbb78a/year.npz") as src:
            original = src["dated"][:-2, 0]
        blend = original + 0.25 * (raw - original)
    else:
        with np.load(sealed(h / CASES[year][1], "sample")) as src:
            original = src["dated"]
        blend = 0.75 * original + 0.25 * raw
    np.testing.assert_array_equal(x[..., 0], original.astype("f4"))
    np.testing.assert_array_equal(fields["blend"], blend)
    fields.update(rea=raw, gp=original, conditional=center, expanded=expanded, **trial)
    save(Path(f"predictions-{year}.npz"), ids=ids, ending=when, obs=obs, tpi=tpi, **fields)
    scores, by_site = [], []
    for k, value in fields.items():
        valid = np.isfinite(obs)
        event = obs > 8
        ranked = select_hours(np.where(valid, value, -1), event.sum(0))
        for label, ix in groups.items():
            scores.append(
                dict(
                    year=year,
                    method=k,
                    group=label,
                    rank_hits=(ranked & event)[:, ix].sum(),
                    on_event=value[event & ix].mean(),
                    **speed_metrics(obs[:, ix], value[:, ix]),
                )
            )
        for j, site in enumerate(ids):
            by_site.append(
                dict(
                    year=year,
                    method=k,
                    site=site,
                    tpi=tpi[j],
                    rank_hits=(ranked[:, j] & event[:, j]).sum(),
                    observed_on_event=obs[event[:, j], j].mean() if event[:, j].any() else np.nan,
                    on_event=value[event[:, j], j].mean() if event[:, j].any() else np.nan,
                    **speed_metrics(obs[:, j : j + 1], value[:, j : j + 1]),
                )
            )
    pd.DataFrame(by_site).to_csv(f"sites-{year}.csv", index=False, mode="x")
    df = pd.DataFrame(scores)
    df.to_csv(f"scores-{year}.csv", index=False, mode="x")
    print(df[df.group.isin(["all", "valley"])].round(4).to_string(index=False), flush=True)
    with np.load(h.parent / "sek2020/grid.npz") as g:
        use = np.isin(g["sites"], ids)
        np.testing.assert_array_equal(g["sites"][use], ids)
        e, n = g["sx"][use], g["sy"][use]

    def expand(v):
        out = np.full((8784 if year == 2020 else 8760, len(ids)), np.nan)
        out[rows] = v
        return out

    changes = []
    for control in ("aloft", "scalar", "expanded", "conditional", "blend", "mlwind"):
        changes.append(
            paired_changes(
                expand(obs), expand(fields["directional"]), expand(fields[control]), e, n, seed=year
            ).assign(control=control)
        )
    pd.concat(changes).to_csv(f"changes-{year}.csv", index=False, mode="x")


def run(h, mode):
    import sklearn

    print("scikit-learn", sklearn.__version__, flush=True)
    gp, ids, when, x, y, test, geo = setup(h)
    if mode == "development":
        output = {k: np.full(test.shape[:2], np.nan) for k in VARIANTS}
        for train, hold in blocks(when):
            estimates = predict(fit(x, y, train), test[hold])
            for k, v in estimates.items():
                output[k][hold] = v
        src = h / "extra-check-958211d/result.npz"
        if digest(src) != "007df8879511bcd7d6593e75db7a517a690f06100be09f0f1c7aeadfbb7ae3ed":
            raise ValueError("wrong expanded control")
        with np.load(src) as d:
            np.testing.assert_array_equal(d["ids"], ids)
            np.testing.assert_array_equal(d["ending"], when)
            score(h, 2020, ids, when, test, output, d["values"][..., 0])
    elif mode == "transfer":
        start = when - HOUR
        train = (start >= np.datetime64("2020-01-08")) & (start < np.datetime64("2020-12-31T22"))
        if train.sum() != 8590:
            raise ValueError("unexpected training margin")
        models = fit(x, y, train)
        for year in CASES:
            times, z, expanded = transfer(h, year, ids, geo, gp)
            score(h, year, ids, times, z, predict(models, z), expanded)
    else:
        raise ValueError(mode)


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
