"""Replay the direction-dependent correction on the national grid using frozen GP maps."""

import argparse
from datetime import datetime
from functools import partial
import hashlib
import os
from pathlib import Path
from time import monotonic

import numpy as np

from .boundary import GRID
from .conditional_grid import CASES, replay
from .corridor import horizon, features, SECTORS
from .corridor_trees import evaluate
from .daily import sealed
from .daily_product import indices, published
from .first_day import sector
from .flow_inputs import FIELDS
from .holdout import SOURCE, MODEL
from .produce import digest, period
from .replay import save
from .retain_holdout import HICAR

TREES = "a1fa46750768bc4c9386771b60be6ba8bdc1a75b70667a7ca73fcde420dcd297"
STATIC = "97ba3b2e9cb22a2cf6b2e18f4c00dd5ae34c312686adfe4cbb01d8102d137f07"


def exposure(p):
    from analysis.wind2020.extract import B, chunk

    path = B / "full_grid/switzerland/.support/sx_500m.zarr"
    y = chunk(path, "y")
    np.testing.assert_array_equal(np.sort(y), p["y"])
    np.testing.assert_array_equal(chunk(path, "x"), p["x"])
    np.testing.assert_array_equal(chunk(path, "azimuth"), np.arange(0, 360, 5))
    sx = chunk(path, "SX_RADIUS500")[:, np.argsort(y)]
    if hashlib.sha256(np.ascontiguousarray(sx)).hexdigest() != str(p["exposure_sha256"]):
        raise ValueError("changed direction sectors")
    return sx


def selected(shape):
    j, i = np.indices(shape)
    dist = np.minimum(np.minimum(j, i), np.minimum(shape[0] - 1 - j, shape[1] - 1 - i))
    use = dist > 12
    # Retain the original target at the rim. Reach full correction where support reaches 1.
    weight = np.minimum(1, (dist[use] - 12) / 28)
    return j[use], i[use], weight


def angles(dem, j, i):
    z = dem.astype(float)
    a = np.empty((SECTORS, len(j)))
    for k in range(0, len(j), 8192):
        sl = slice(k, k + 8192)
        a[:, sl] = horizon(z, i[sl], j[sl])
    return a


def linear_weather(fields, h, n, row, col):
    """Interpolate components at 250 m centres. Never mix in the station prefix."""
    from scipy.ndimage import map_coordinates

    coords = (np.stack([row, col]) - 1.5) / 4

    def component(key):
        a = fields[key][h, n:].reshape(265, 370)
        v = map_coordinates(a, coords, order=1, mode="constant", cval=np.nan)
        if not np.isfinite(v).all():
            raise ValueError("missing or out-of-domain wind")
        return v

    weather = {}
    for suffix in ("10M_AV", "ml71"):
        u = component("U_" + suffix)
        v = component("V_" + suffix)
        weather["U_" + suffix] = u[None, :]
        weather["V_" + suffix] = v[None, :]
        weather["WSPEED_" + suffix] = np.hypot(u, v)[None, :]
    # SX uses the instantaneous sector, distinct from the hourly mean wind.
    az = sector({"NWP_U_10M": component("U_10M"), "NWP_V_10M": component("V_10M")})
    return weather, az


def prepare(root, date, ix, *, cells=False, linear=False, alternative=None, case=None):
    day = date.date().isoformat()
    cycle_id, block_id, key, expected = CASES[day] if case is None else case
    cycle = root / "data" / f"cycle-{cycle_id}"
    block = root / "hybrid" / f"block-{block_id}"
    path, meta, identity = published(block)
    target = block / "target.npz"
    data = sealed(cycle, "cycle")
    post = sealed(cycle, "posterior")
    static = root / "hybrid/withhold-6033154/grid.npz"
    geo = root / "sek2020_v1/grid.npz"
    trees = Path(os.environ["TREE_FILE"])
    if (
        identity[:2] != (SOURCE, HICAR)
        or meta["hours"] != 24
        or digest(path) != expected
        or digest(target) != meta["inputs"][26]
        or digest(geo) != GRID
        or digest(static) != STATIC
        or not target.with_suffix(".npz.ready").is_file()
        or digest(trees) != TREES
        or not trees.with_suffix(".npz.ready").is_file()
    ):
        raise ValueError("wrong source, day or tree table")
    tick = monotonic()
    with (
        np.load(data) as w,
        np.load(post) as p,
        np.load(target) as old,
        np.load(static) as g,
        np.load(geo) as b,
        np.load(trees) as m,
    ):
        ids = m["ids"]
        model = (m[key + "_offset"], m[key + "_trees"])
        use = np.isin(b["sites"], ids)
        np.testing.assert_array_equal(b["sites"][use], ids)
        j, i = indices(p, dict(ids=ids, excluded=b["sites"], e=b["sx"][use], n=b["sy"][use]))
        if (
            old["posterior_sha256"] != digest(post)
            or p["policy"] != "observed"
            or p["sources_sha256"] != digest(cycle / "sources")
            or p["inputs"][0] != digest(data)
            or p["inputs"][2] != MODEL
            or p["inputs"][3] != STATIC
            or len(ids) != 48
        ):
            raise ValueError("incorrect GP or weather binding")
        np.testing.assert_array_equal(p["context"], w["ids"])
        for name in ("context", "context_count", "ending_utc", "lag_fill"):
            np.testing.assert_array_equal(p[name], old[name])
        for name in ("x", "y"):
            np.testing.assert_array_equal(p[name], g[name])
        np.testing.assert_array_equal(p["ending_utc"], w["ending_utc"])
        np.testing.assert_array_equal(
            p["ending_utc"], np.array(period(date, 24)[1:], dtype="datetime64[s]")
        )
        np.testing.assert_array_equal(old["support"][j, i], 1)
        gp = old["speed_m_s"][ix]
        np.testing.assert_array_equal(gp, p["speed"][ix])
        dem = g["TOPO_DEM"]
        np.testing.assert_array_equal(dem, b["dem"])
        if cells:
            row, col, weight = j, i, np.ones(len(i))
        else:
            row, col, weight = selected(dem.shape)
        provenance = dict(posterior_sha256=old["posterior_sha256"])
        if alternative is not None:
            if cells or not linear:
                raise ValueError("alternative GP requires national interpolated replay")
            speed, recipe = alternative
            if speed.shape != gp.shape or not np.isfinite(speed).all() or speed.min() < 0:
                raise ValueError("invalid alternative GP")
            for z in range(len(ix)):
                frozen = gp[z, row, col].astype(float)
                gp[z, row, col] = frozen + weight * (speed[z, row, col] - frozen)
            provenance = dict(reference_posterior_sha256=old["posterior_sha256"], recipe=recipe)
        rays = angles(dem, row, col)
        terrain = (g["TOPO_TPI_2000M"][row, col], g["TOPO_TPI_500M"][row, col], dem[row, col], rays)
        print("terrain seconds", monotonic() - tick, len(row), flush=True)
        sx = exposure(p)
        n = len(p["context"])
        addr = n + (row // 4) * 370 + col // 4
        fields = {k: w["NWP_" + k] for k in FIELDS if k != "SX_500M_10M"}
        if linear:
            for k in ("U_10M", "V_10M"):
                fields[k] = w["NWP_" + k]
        else:
            az = sector(w)
        print("input seconds", monotonic() - tick, flush=True)
        result = gp.copy()
        raw = []
        for z, h in enumerate(ix):
            start = monotonic()
            if linear:
                weather, direction = linear_weather(fields, h, n, row, col)
            else:
                weather = {k: v[h, addr][None, :] for k, v in fields.items()}
                direction = az[h, addr]
            weather["SX_500M_10M"] = sx[direction, row, col][None, :]
            base = gp[z, row, col][None, :]
            value = evaluate(model, features(base, weather, *terrain))[0]
            result[z, row, col] = base[0] + weight * (value - base[0])
            raw.append(fields["WSPEED_10M_AV"][h, n + (j // 4) * 370 + i // 4])
            print("hour", h, "correction seconds", monotonic() - start, flush=True)
        if not np.isfinite(result).all() or result.min() < 0:
            raise ValueError("invalid target")
        sample = dict(
            weather="all" if alternative is not None else "linear" if linear else "replicated",
            ids=ids,
            ending_utc=old["ending_utc"][ix],
            table_sha=TREES,
            control_sha=expected,
            speed=gp[:, j, i],
            conditional=result[:, j, i],
            raw=np.stack(raw),
        )
        if cells:
            save(Path(day + ".npz"), **sample)
            return
        sample["update"] = "bounded_trial"
        save(
            Path("target.npz"),
            weather=sample["weather"],
            conditioning="bounded_trial",
            speed_m_s=gp,
            conditional=result,
            table_sha=TREES,
            control_sha=expected,
            **provenance,
            **{k: old[k] for k in ("context", "domain_sha256", "support")},
            **{k: old[k][ix] for k in ("ending_utc", "context_count", "lag_fill")},
        )
    return block, path, meta, identity, sample, j, i


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("day", choices=["cells", *CASES])
    parser.add_argument("mode", nargs="?", choices=["pilot", "day"])
    parser.add_argument("--linear", action="store_true")
    args = parser.parse_args()
    if (args.day == "cells") != (args.mode is None):
        parser.error("specify pilot or day only for a dated replay")
    if args.day == "cells":
        for d in CASES:
            prepare(
                args.root, datetime.fromisoformat(d), np.arange(24), cells=True, linear=args.linear
            )
    else:
        replay(
            args.root,
            args.day,
            args.mode,
            os.environ["COORDINATOR_COMMIT"],
            prepare_target=partial(prepare, linear=args.linear),
            kind="bounded_trial",
        )
