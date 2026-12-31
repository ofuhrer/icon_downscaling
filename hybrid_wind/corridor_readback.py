"""Cold check of national full-weather speed, vector and packed interval replays."""

from datetime import datetime
import json
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import inspect
from .boundary import GRID
from .conditional_grid import CASES
from .corridor_domain import adjacent, phase, repeated_hour, stats, NAMES
from .corridor_grid import TREES, STATIC
from .daily import sealed
from .daily_product import indices, published
from .envelope_archive import audit
from .holdout import SOURCE, MODEL
from .joint import calibration
from .produce import digest
from .replay import save
from .retain_holdout import HICAR
from .year_samples import StationBounds

REV = "b78d8948dc8be13c642e25122bec68b083ba671e"
JOBS = {"2020-02-11": 6036045, "2020-07-15": 6036046, "2023-01-01": 6036047}


PILOT = (6036039, "0a156e8dd81c6bb8b6f0992cd268f9ecc333f5efa108909ae6c283ddf9a580b5")


def compare_pilot(root, trial, e, pilot=PILOT):
    job, sha = pilot
    short = root / f"hybrid/check-{job}"
    evidence = sealed(short, "evidence")
    if digest(evidence) != sha:
        raise ValueError("changed pilot")
    (prior,) = (short / "result").glob("*.nc")
    with np.load(evidence) as a:
        if (
            digest(prior) != a["wind"]
            or digest(short / "limits.nc") != a["limits"]
            or a["recipe"] != e["recipe"]
        ):
            raise ValueError("unverified pilot files")
        for k in ("hashes", "lower", "upper", "conditional"):
            np.testing.assert_array_equal(e[k][1:2], a[k])
        np.testing.assert_array_equal(e["bounds"][:, 1:2], a["bounds"])
    repeated_hour(prior, trial)
    print("matched both full packed limits", flush=True)


def check(root, day, geo, tpi, *, job, case, revision, pilot=None):
    cycle, base_id, _, control = case
    work = root / f"hybrid/check-{job}"
    archive = root / f"hybrid/block-{base_id}"
    base, meta, ident = published(archive)
    (wind,) = (work / "result").glob("*.nc")
    m, key = inspect(wind)
    target = work / "target.npz"
    sample = sealed(work, "sample")
    evidence = sealed(work, "evidence")
    old = archive / "target.npz"
    post = sealed(root / f"data/cycle-{cycle}", "posterior")
    if (
        key != (revision, *ident[1:])
        or ident[:2] != (SOURCE, HICAR)
        or digest(base) != control
        or digest(old) != meta["inputs"][26]
        or m["kind"] != "bounded_trial"
        or m["hours"] != 24
        or m["inputs"] != [*meta["inputs"][:26], digest(target), *meta["inputs"][-3:]]
    ):
        raise ValueError("changed forcing, calendar or model")
    inside = geo["swiss"]
    with (
        np.load(sample) as s,
        np.load(evidence) as e,
        np.load(target) as t,
        np.load(old) as ref,
        np.load(post) as p,
    ):
        sig = dict(wind=digest(wind), recipe=str(e["recipe"]), target=digest(target))
        recipe = json.loads(sig["recipe"])
        table, fit = calibration(datetime.fromisoformat(day))
        expected = [
            *p["inputs"][:4],
            str(p["exposure_sha256"]),
            str(p["sources_sha256"]),
            "observed",
            "joint-v1",
            table,
            fit,
        ]
        if (
            recipe != dict(revision=revision, weather="all", source=expected, trees=TREES)
            or expected[2:4] != [MODEL, STATIC]
            or t["recipe"] != e["recipe"]
            or t["weather"] != "all"
            or s["weather"] != "all"
            or t["reference_posterior_sha256"] != digest(post)
            or t["table_sha"] != TREES
            or t["control_sha"] != control
            or s["product_sha"] != sig["wind"]
            or s["target_sha"] != sig["target"]
            or e["sample"] != digest(sample)
            or e["wind"] != sig["wind"]
        ):
            raise ValueError("different wind or table")
        for k in ("context", "domain_sha256", "support", "ending_utc", "context_count", "lag_fill"):
            np.testing.assert_array_equal(t[k], ref[k])
        np.testing.assert_array_equal(t["ending_utc"], s["ending_utc"])
        use = np.isin(geo["sites"], s["ids"])
        np.testing.assert_array_equal(geo["sites"][use], s["ids"])
        j, i = indices(
            p, dict(ids=s["ids"], excluded=geo["sites"], e=geo["sx"][use], n=geo["sy"][use])
        )
        y, x = np.indices(inside.shape)
        rim = np.minimum.reduce((x, y, inside.shape[0] - 1 - y, inside.shape[1] - 1 - x)) <= 12
        frozen = ref["speed_m_s"][:, rim]
        for k, col in (("speed_m_s", "speed"), ("conditional", "conditional")):
            data = t[k]
            np.testing.assert_array_equal(data[:, rim], frozen)
            np.testing.assert_array_equal(data[:, j, i], s[col])
        np.testing.assert_array_equal(t["support"][inside], 1)
        capture = StationBounds((j, i), s)
        receipt = audit(work / "limits.nc", wind, sig, capture=capture)
        if receipt["sha256"] != e["limits"]:
            raise ValueError("unverified limits")
        np.testing.assert_array_equal(e["hashes"], receipt["hashes"])
        np.testing.assert_array_equal(e["bounds"], np.stack(capture.hours, axis=1))
        if pilot is not None:
            compare_pilot(root, wind, e, pilot)
        print(day, "verified target rim, 24 packed pairs and station limits", flush=True)
        edges, vec, rows, phases = [], [], [], []
        with nc.Dataset(base) as a, nc.Dataset(wind) as b:
            for k in ("x", "y", "time", "station_support", "lag_fill", "context_count"):
                np.testing.assert_array_equal(field(a[k]), field(b[k]))
            np.testing.assert_array_equal(field(b["station_support"]), t["support"])
            for h in range(24):
                before, after = [[field(f[k], h) for k in NAMES] for f in (a, b)]
                for k, value in zip(NAMES, after, strict=True):
                    np.testing.assert_array_equal(s["trial_" + k][h], value[j, i])
                if np.any(np.hypot(*after[1:]) > after[0] + 2e-5):
                    raise ValueError("speed inconsistent with vector")
                rows.append(
                    [
                        stats(sel, before, after)
                        for sel in (inside, inside & (tpi > 50), inside & (tpi < -50))
                    ]
                )
                edges.append(adjacent(inside, before[0], after[0]))
                vec.append(
                    adjacent(inside, np.stack(before[1:], -1), np.stack(after[1:], -1), vector=True)
                )
                phases.append(phase(inside, after[0]))
    save(
        Path(day + ".npz"),
        job=job,
        day=day,
        control=control,
        product=sig["wind"],
        sample=digest(sample),
        evidence=digest(evidence),
        rows=np.array(rows),
        edges=np.array(edges),
        vector=np.array(vec),
        phase=np.array(phases),
    )
    for label, counts in (("speed", edges), ("vector", vec)):
        totals = np.sum(counts, axis=0)
        print(
            day, label, "within, across", (totals[:, 1:3] / totals[:, 0, None]).tolist(), flush=True
        )


def run(root, *, jobs=JOBS, cases=CASES, revision=REV, pilots=None):
    if pilots is None:
        pilots = {"2020-02-11": PILOT}
    geo = root / "sek2020_v1/grid.npz"
    grid = root / "hybrid/withhold-6033154/grid.npz"
    if digest(geo) != GRID or digest(grid) != STATIC:
        raise ValueError("changed grid")
    with np.load(geo) as b, np.load(grid) as g:
        np.testing.assert_array_equal(b["e"], g["x"])
        np.testing.assert_array_equal(b["n"], g["y"])
        for day, job in jobs.items():
            check(
                root,
                day,
                b,
                g["TOPO_TPI_2000M"],
                job=job,
                case=cases[day],
                revision=revision,
                pilot=pilots.get(day),
            )


if __name__ == "__main__":
    run(Path(sys.argv[1]))
