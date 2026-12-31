"""Perturb only the station reports in the bounded national directional model."""

from contextlib import chdir
from datetime import datetime
import os
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .block import DirectDomain
from .boundary import GRID
from .conditional_grid import CASES
from .corridor_baseline import SAMPLES
from .corridor_block import targets
from .corridor_grid import TREES, STATIC
from .corridor_window import select
from .daily import sealed
from .daily_product import published, indices
from .envelope import envelope, pack_bounds
from .history import predict, directional_hours
from .holdout import MODEL, SOURCE
from .joint import calibration
from .network_transfer import MASK, networks
from .produce import FIELDS, period, bounded_target, digest
from .publish import write_text
from .replay import save
from .retain_holdout import HICAR
from .spread import STEP
from .stages import increment, average

CONTROLS = {
    "2019-01-09": (6036131, "e72fa7045f42ab5bf1ab38c322e205fd3b41b209e2b013f33b24f2f40fdcbb09"),
    "2019-07-07": (6036133, "57a2524363f09ac003b1fdaf92df0a0647acf006391dd2f2cffde90fd9b7774d"),
    "2023-01-01": (6036047, SAMPLES["2023-01-01"]),
}
NAMES = ("dated", "early", "fixed")
STAGES = ("gp", "directional", "bounded", "adjusted", "projected")
GROUPS = ("full", "high", "valley", "strong")


def summaries(base, trial, tpi, support):
    """Use the original projected strong-wind mask for every stage and variant."""
    original, changed = base[-1], trial[-1]
    delta = [a - b for a, b in zip(trial[:-1], base[:-1], strict=True)]
    speed = changed[..., 0] - original[..., 0]
    vector = np.hypot(*(changed - original)[..., 1:].transpose(2, 0, 1))
    if not np.isfinite(speed + vector).all():
        raise ValueError("invalid projected winds")
    strong = original[..., 0] > 8
    masks = (support, support & (tpi > 50), support & (tpi < -50), support & strong)
    rows = []
    for g in masks:
        rows.append(
            [
                g.sum(),
                *[abs(v[g]).sum(dtype=float) for v in delta],
                abs(speed[g]).sum(),
                speed[g].sum(),
                vector[g].sum(),
                (abs(speed[g]) > 1).sum(),
                (strong[g] & (changed[..., 0][g] <= 8)).sum(),
                (~strong[g] & (changed[..., 0][g] > 8)).sum(),
            ]
        )
    return np.array(rows)


def infer(inputs, block, day, ix, station, y, key, table):
    Path(key).mkdir()
    with chdir(key):
        if key != "dated":
            save(Path("reports.npz"), **dict(station, y=y))
            inputs = [inputs[0], Path("reports.npz"), *inputs[2:]]
        predict(
            *inputs,
            joint_table=table,
            directional_trees=Path(os.environ["TREE_FILE"]),
            directional_window=(int(ix[0]), len(ix)),
        )
        _, stats = targets(inputs, table, block, day, ix, os.environ["COORDINATOR_COMMIT"])
        with np.load("target.npz") as t:
            return t["speed_m_s"], t["conditional"], stats


def stages(dom, pair, base, gp, center, support):
    target = bounded_target(base, gp, center)
    tapered = base + support * (target - base)
    vel = increment(pair, tapered, dom.mesh.mix, dom.mesh.agl)
    adjusted = average(vel, *dom.rotation)[..., 0]
    return target, tapered, adjusted


def run(s, archive, day, start, count):
    date = datetime.fromisoformat(day)
    job, sha = CONTROLS[day]
    ix = np.array(directional_hours((start, count), 24))
    case = select(s, archive, day)[0] if day.startswith("2019") else CASES[day]
    cycle = s / f"data/cycle-{case[0]}"
    block = s / f"hybrid/block-{case[1]}"
    prior = s / f"hybrid/check-{job}"
    sample = sealed(prior, "sample")
    path, meta, identity = published(block)
    targ = prior / "target.npz"
    (wind,) = (prior / "result").glob("*.nc")
    post = sealed(cycle, "posterior")
    src = (cycle / "sources").read_text().splitlines()
    if (
        os.environ["HICAR_COMMIT"] != HICAR
        or identity[:2] != (SOURCE, HICAR)
        or len(src) != 6
        or src[:4] != [SOURCE, HICAR, day + "T00", "24"]
        or src[-1] != MODEL
        or digest(sample) != sha
        or digest(path) != case[3]
        or meta["hours"] != 24
    ):
        raise ValueError("wrong wind reference")
    repo = s / ("hybrid-" + SOURCE[:7])
    inputs = [
        sealed(cycle, "cycle"),
        repo / (src[4] + ".npz"),
        repo / (MODEL + ".npz"),
        s / "hybrid/withhold-6033154/grid.npz",
    ]
    mask = s / "hybrid-0ca3ede/archive-mask.npz"
    geo = s / "sek2020_v1/grid.npz"
    dates = period(date, 24)
    ends = np.array(dates[1:], dtype="datetime64[s]")
    table = s / "hybrid-f65469e" / (calibration(date)[0] + ".npz")
    if not all(a.with_suffix(".npz.ready").is_file() for a in (*inputs, targ, mask)) or list(
        map(digest, [*inputs[1:], mask, geo])
    ) != [src[4], MODEL, STATIC, MASK, GRID]:
        raise ValueError("unverified weather, station or terrain sources")
    with (
        np.load(sample) as ref,
        np.load(targ) as t,
        np.load(post) as p,
        np.load(geo) as g,
        np.load(mask) as m,
        np.load(inputs[1]) as a,
    ):
        if (
            ref["product_sha"] != digest(wind)
            or ref["target_sha"] != digest(targ)
            or ref["table_sha"] != TREES
            or ref["control_sha"] != case[3]
            or t["reference_posterior_sha256"] != digest(post)
        ):
            raise ValueError("wrong retained targets")
        np.testing.assert_array_equal(p["inputs"], list(map(digest, inputs)))
        np.testing.assert_array_equal(p["context"], a["ids"])
        for f in (t, p, ref):
            np.testing.assert_array_equal(f["ending_utc"], ends)
        ids = ref["ids"]
        use = np.isin(g["sites"], ids)
        np.testing.assert_array_equal(g["sites"][use], ids)
        j, i = indices(p, dict(ids=ids, excluded=g["sites"], e=g["sx"][use], n=g["sy"][use]))
        rows = np.searchsorted(a["ending_utc"], ends)
        np.testing.assert_array_equal(a["ending_utc"][rows], ends)
        obs = a["y"]
        cases, keep, _ = networks(m, a["ids"], ends, obs[rows])
        counts = np.stack([np.isfinite(cases[k][ix]).sum(1) for k in NAMES])
        np.testing.assert_array_equal(counts[0], t["context_count"][ix])
        if counts.min() < 10:
            raise ValueError("too few reports")
        maps = {"dated": (t["speed_m_s"][ix], t["conditional"][ix], None)}
        support = t["support"]
        if not (support[j, i] == 1).all() or (support == 1).sum() != 1372000:
            raise ValueError("changed national domain")
        out = dict(
            ids=ids,
            ending=ends[ix],
            hours=ix,
            names=NAMES,
            stages=STAGES,
            groups=GROUPS,
            members=a["ids"][keep],
            counts=counts,
            sample=sha,
            mask=MASK,
            revision=os.environ["COORDINATOR_COMMIT"],
        )
        for key in NAMES:
            if key == "dated" and count != 1:
                continue
            reports = obs.copy()
            reports[rows] = cases[key]
            fresh = infer(inputs, block, date, ix, a, reports, key, table)
            if key == "dated":
                for old, new in zip(maps[key][:2], fresh[:2], strict=True):
                    np.testing.assert_array_equal(old, new)
                print("matched both retained target grids exactly", flush=True)
            maps[key] = fresh
    with np.load(inputs[3]) as g:
        tpi = g["TOPO_TPI_2000M"]
    dom = DirectDomain(block / "domain.nc")
    np.testing.assert_array_equal(support, dom.support.astype("f4"))
    files = [block / d.strftime("%Y%m%dT%H%M%S.npz") for d in dates[start : start + count + 1]]
    hashes = meta["inputs"]
    if [
        dom.digest,
        *map(digest, files),
        *(dom.provenance[k] for k in ("weights", "donors", "hhl")),
    ] != [hashes[0], *hashes[start + 1 : start + count + 2], *hashes[-3:]]:
        raise ValueError("different 3D forcing")
    left = dom.load(files[0], dates[start])
    with nc.Dataset(wind) as f, nc.Dataset(prior / "limits.nc") as limits:
        for r, h in enumerate(ix):
            right = dom.load(files[r + 1], dates[h + 1])
            pair = np.stack([dom.mesh.at10(w) for w in (left, right)])
            base = np.hypot(pair[:, 0], pair[:, 1]).mean(0)
            for key in NAMES:
                gp, center, stats = maps[key]
                target, tapered, adjusted = stages(dom, pair, base, gp[r], center[r], support)
                if key == "dated":
                    original = np.stack([field(f[k], int(h)) for k in FIELDS], axis=-1)
                    residual = float(f["max_flux_error"][h])
                if key != "dated" or count == 1:
                    projected = dom.hour(left, right, tapered, 0.75, increments=True)
                    value = np.stack(
                        [projected[k].astype("f4").astype(float) for k in FIELDS], axis=-1
                    )
                    err = projected["max_flux_error"]
                    if key == "dated":
                        np.testing.assert_array_equal(original, value)
                        np.testing.assert_equal(residual, err)
                        print("matched archived wind and flux residual exactly", flush=True)
                else:
                    value, err = original, residual
                if not 0 <= err <= 1e-8 or np.any(
                    np.hypot(value[..., 1], value[..., 2]) > value[..., 0] + 2e-5
                ):
                    raise ValueError("invalid closure or wind")
                if key == "dated":
                    from .envelope import NAMES as LIMITS

                    bounds = np.stack([np.asarray(limits[k][h])[j, i] for k in LIMITS])
                else:
                    lo, hi = envelope(
                        *(stats[k][r].astype(float) for k in ("lower", "upper", "conditional")),
                        value[..., 0],
                    )
                    bounds = pack_bounds(lo, hi, value[..., 0], support)[:, j, i] * STEP
                trace = (gp[r].astype(float), center[r].astype(float), target, adjusted, value)
                if key == "dated":
                    dense = trace
                else:
                    out.setdefault(key + "_totals", []).append(
                        summaries(dense, trace, tpi, support == 1)
                    )
                out.setdefault(key + "_sites", []).append(np.stack([v[j, i] for v in trace[:-1]]))
                out.setdefault(key + "_winds", []).append(value[j, i])
                out.setdefault(key + "_limits", []).append(bounds)
                out.setdefault(key + "_flux", []).append(err)
                print(day, h, key, counts[NAMES.index(key), r], err, flush=True)
            left = right
    save(Path("sample.npz"), **out)
    write_text(Path("sample.sha256"), digest(Path("sample.npz")) + "  sample.npz\n")


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5]))
