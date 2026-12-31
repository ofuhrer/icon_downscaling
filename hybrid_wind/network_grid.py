"""Replay 2020 winds with only reports also available in 2005. Keep both analyses private."""

from datetime import datetime
import os
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .block import DirectDomain
from .boundary import GRID
from .conditional_grid import CASES, hours
from .daily import sealed
from .daily_product import indices, published
from .history import predict
from .holdout import MODEL, SOURCE
from .network_replay import matching_hours
from .produce import FIELDS, calculate, digest, period
from .replay import save
from .retain_holdout import HICAR

MASK = "86c051bab3925201031bd316da67f0791029ac9dcdb789d5f97508cc11685bae"
GROUPS = ["full_support", "high", "valley", "dense_above8"]
METRICS = ["n", "gp_abs", "signed", "abs", "vector", "over1", "lost8", "new8"]


def intersect(mask, station, ends):
    """Match interval starts. Use 2020 values exclusively, retaining the original column order."""
    np.testing.assert_array_equal(mask["context"], station["ids"])
    first, second = matching_hours(mask["ending"])
    ix = np.searchsorted(mask["ending"][second], ends)
    np.testing.assert_array_equal(mask["ending"][second[ix]], ends)
    rows = np.searchsorted(station["ending_utc"], ends)
    np.testing.assert_array_equal(station["ending_utc"][rows], ends)
    y = station["y"].copy()
    active = mask["active"]
    np.testing.assert_array_equal(active[second[ix]], np.isfinite(y[rows]))
    y[rows] = np.where(active[first[ix]], y[rows], np.nan)
    count = np.isfinite(y[rows]).sum(1)
    if (count < 10).any() or (count >= active[second[ix]].sum(1)).any():
        raise ValueError("ineffective mask or insufficient reports")
    return y, count


def statistics(control, sparse, gp_change, full, tpi):
    """All differences are sparse minus dense, with equal weight per supported cell-hour."""
    old, new = control["speed"], sparse["speed"]
    diff = new - old
    vector = np.hypot(sparse["u"] - control["u"], sparse["v"] - control["v"])
    values = [
        abs(gp_change),
        diff,
        abs(diff),
        vector,
        abs(diff) > 1,
        (old > 8) & (new <= 8),
        (old <= 8) & (new > 8),
    ]
    groups = [full, full & (tpi > 50), full & (tpi < -50), full & (old > 8)]
    return np.array([[g.sum(), *(x[g].sum(dtype=float) for x in values)] for g in groups])


def replay(root, day, mode):
    ix = hours(mode)
    if day not in ("2020-02-11", "2020-07-15") or os.environ["HICAR_COMMIT"] != HICAR:
        raise ValueError("expected storm or summer control")
    repo = Path(os.environ["REPO_ROOT"])
    cycle_id, job, _, expected = CASES[day]
    cycle = root / "data" / f"cycle-{cycle_id}"
    block = root / "hybrid" / f"block-{job}"
    base, meta, identity = published(block)
    weather, posterior = (sealed(cycle, k) for k in ("cycle", "posterior"))
    target = block / "target.npz"
    grid = root / "hybrid/withhold-6033154/grid.npz"
    geo = root / "sek2020_v1/grid.npz"
    mask = repo / "archive-mask.npz"
    frozen = root / ("hybrid-" + SOURCE[:7])
    src = (cycle / "sources").read_text().splitlines()
    stations, model = [frozen / (key + ".npz") for key in src[4:]]
    if (
        identity[:2] != (SOURCE, HICAR)
        or src != [SOURCE, HICAR, day + "T00", "24", digest(stations), MODEL]
        or digest(base) != expected
        or meta["hours"] != 24
        or digest(target) != meta["inputs"][26]
        or digest(geo) != GRID
        or digest(mask) != MASK
        or digest(model) != MODEL
        or not all(
            p.with_suffix(".npz.ready").is_file() for p in (mask, stations, model, grid, target)
        )
    ):
        raise ValueError("wrong controls or mask")
    dates = period(datetime.fromisoformat(day), 24)
    ends = np.array(dates[1:], dtype="datetime64[s]")
    sites = os.environ["TEST_SITES"].split(",")
    with np.load(mask) as a, np.load(stations) as b:
        y, counts = intersect(a, b, ends)
        if (
            len(set(sites)) != 48
            or set(sites) & set(b["ids"])
            or not set(sites) <= set(b["excluded"])
        ):
            raise ValueError("invalid verification network")
        trial = Path("thinned.npz")
        save(trial, **dict(b, y=y))
    with np.load(posterior) as p, np.load(target) as t, np.load(geo) as g, np.load(grid) as f:
        np.testing.assert_array_equal(p["ending_utc"], ends)
        np.testing.assert_array_equal(
            p["inputs"], [digest(k) for k in (weather, stations, model, grid)]
        )
        if p["policy"] != "observed" or t["posterior_sha256"] != digest(posterior):
            raise ValueError("wrong original posterior")
        use = np.isin(g["sites"], sites)
        np.testing.assert_array_equal(g["sites"][use], sites)
        j, i = indices(p, dict(ids=sites, excluded=g["sites"], e=g["sx"][use], n=g["sy"][use]))
        support = t["support"]
        full = support == 1
        tpi = f["TOPO_TPI_2000M"]
        old = t["speed_m_s"][ix]
        np.testing.assert_array_equal(old, p["speed"][ix])
        if full.sum() != 1372000 or not full[j, i].all():
            raise ValueError("wrong comparison region")
        result = predict(weather, trial, model, grid, width_hours=ix)
        inputs = p["inputs"].tolist()
        inputs[1] = digest(trial)
        np.testing.assert_array_equal(
            result["identity"],
            [*inputs, p["exposure_sha256"].item(), p["sources_sha256"].item(), "observed"],
        )
        np.testing.assert_array_equal(result["loo_count"], counts[ix])
        sparse = result["speed"]
        if mode == "pilot":
            original = predict(weather, stations, model, grid, width_hours=ix)
            np.testing.assert_array_equal(original["speed"], old)
        data = dict(
            ids=sites,
            ending_utc=ends[ix],
            counts=counts[ix],
            full_counts=p["context_count"][ix],
            station=src[4],
            mask=MASK,
            control=expected,
            gp=old[:, j, i],
            sparse_gp=sparse[:, j, i],
            revision=os.environ["COORDINATOR_COMMIT"],
        )
    start, stop = int(ix[0]), int(ix[-1]) + 1
    dates = dates[start : stop + 1]
    paths = [block / t.strftime("%Y%m%dT%H%M%S.npz") for t in dates]
    files = [block / k for k in ("domain.nc", "weights.nc", "donors.npy", "HHL.npy")]
    hashes = meta["inputs"]
    if [digest(k) for k in files + paths] != [
        hashes[0],
        *hashes[-3:],
        *hashes[start + 1 : stop + 2],
    ]:
        raise ValueError("changed direct forcing")
    dom = DirectDomain(files[0])
    np.testing.assert_array_equal(support, dom.support.astype("f4"))
    if not np.isfinite(sparse).all() or (sparse < 0).any():
        raise ValueError("invalid thinned speeds")
    rows = []
    total = np.zeros_like(support, dtype=float)
    with nc.Dataset(base) as f:
        np.testing.assert_array_equal(field(f["station_support"]), support)
        if mode == "pilot":
            for _, out in calculate(dom, paths, dates, old, support):
                for name in FIELDS:
                    np.testing.assert_array_equal(out[name].astype("f4"), f[name][start])
                np.testing.assert_array_equal(out["max_flux_error"], f["max_flux_error"][start])
            print("matched original GP, projection and residual exactly", flush=True)
        for r, (t, out) in enumerate(calculate(dom, paths, dates, sparse, support)):
            if t != dates[r + 1] or not 0 <= out["max_flux_error"] <= 1e-8:
                raise ValueError("wrong time or closure")
            ctrl = {k: field(f[k], int(ix[r])) for k in FIELDS}
            test = {k: out[k].astype("f4").astype(float) for k in FIELDS}
            if not np.all(np.hypot(test["u"], test["v"]) <= test["speed"] + 2e-5):
                raise ValueError("invalid surface winds")
            total += test["speed"] - ctrl["speed"]
            for name in FIELDS:
                data.setdefault(name, []).append(ctrl[name][j, i])
                data.setdefault("sparse_" + name, []).append(test[name][j, i])
            data.setdefault("residual", []).append(out["max_flux_error"])
            rows.append(statistics(ctrl, test, sparse[r] - old[r], full, tpi))
    delta = total[full] / len(ix)
    data["mean_abs_quantiles"] = np.quantile(abs(delta), [0.5, 0.95, 0.99, 1.0])
    data["mean_over01"] = np.mean(abs(delta) > 0.1)
    if len(rows) != len(ix) or not np.isfinite(rows).all():
        raise ValueError("incomplete replay")
    print("sparse reports, mean change quantiles", counts[ix], data["mean_abs_quantiles"])
    save(Path("sample.npz"), **data, totals=rows)


if __name__ == "__main__":
    replay(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
