"""Isolate replicated GP inputs in matched 17 by 17 patches around evaluation sites."""

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import map_coordinates

from .boundary import GRID
from .conditional_grid import CASES, hours
from .corridor import features
from .corridor_domain import LINEAR_JOBS, LINEAR_REV
from .corridor_grid import TREES, STATIC, angles, exposure, linear_weather
from .corridor_trees import evaluate
from .daily import sealed
from .daily_product import indices
from .first_day import sector
from .holdout import MODEL, SOURCE
from .portable import Frozen
from .produce import digest
from .replay import save
from .retain_holdout import HICAR

LEVELS = ("10M_AV", "10M", "ml71", "ml80", "pl700", "pl850")
VECTORS = {prefix + level for level in LEVELS for prefix in ("U_", "V_", "WSPEED_")}
VARIANTS = ("replicated", "vectors", "all")


CHECKS = {
    "2020-02-11": "05dec6a091b82868b853fff686d1d3b23a3e11239075dacb51deab97815b9273",
    "2020-07-15": "75e9a9b1737591008f36e739b606637aa7291ed4eb41d43164873c9824476ec4",
    "2023-01-01": "7371a2a19e1fbbd5e1e66fdaf73c898ba8641b0f68d2c836dae26d6862fed84f",
}


def patches(j, i):
    """Exactly four edges per parent-grid offset on each of 17 lines in each direction."""
    y, x = np.indices((17, 17))
    row = ((j // 4 * 4 - 6)[:, None] + y.ravel()).ravel()
    col = ((i // 4 * 4 - 6)[:, None] + x.ravel()).ravel()
    station = np.arange(len(j)) * 289 + (j % 4 + 6) * 17 + i % 4 + 6
    np.testing.assert_array_equal(row[station], j)
    np.testing.assert_array_equal(col[station], i)
    return row, col, station


def jumps(a):
    z = a.reshape(-1, 17, 17).astype(float)
    # Origin is two cells past a parent edge. First edge ends at offset three.
    edges = [np.abs(np.diff(z, axis=axis)) for axis in (1, 2)]
    return np.stack(
        [
            0.5
            * (
                edges[0][:, (k + 1) % 4 :: 4, :].mean((1, 2))
                + edges[1][:, :, (k + 1) % 4 :: 4].mean((1, 2))
            )
            for k in range(4)
        ],
        axis=-1,
    )


def smooth(data, coords, *, workers=1):
    """Use wind components where available. The archived lag and lead contain only speed."""
    if workers == 1:
        values = {k: map_coordinates(v, coords, order=1, cval=np.nan) for k, v in data.items()}
    else:
        # Share one coordinate array. Six speeds are replaced by vector magnitudes below.
        grid = np.asarray(coords)
        derived = {"WSPEED_" + level for level in LEVELS}
        keys = [k for k in data if k not in derived]

        def sample(k):
            return k, map_coordinates(data[k], grid, order=1, cval=np.nan)

        with ThreadPoolExecutor(max_workers=workers) as pool:
            values = dict(pool.map(sample, keys))
    for level in LEVELS:
        values["WSPEED_" + level] = np.hypot(values["U_" + level], values["V_" + level])
    if not all(np.isfinite(v).all() for v in values.values()):
        raise ValueError("missing interpolated weather")
    return values


def predict_cells(gp, a, c, g, p, m, key, row, col, sx, base, ix, *, patch=None, probe=None):
    """Use the same GP and tree calculations for single cells and patch diagnostics."""
    loc, expected = (slice(None), None) if patch is None else patch
    n = len(c["ids"])
    t = np.searchsorted(c["ending_utc"], a["ending_utc"])
    np.testing.assert_array_equal(c["ending_utc"][t], a["ending_utc"])
    obs = c["y"][t]
    np.testing.assert_array_equal(np.isfinite(obs).sum(1), p["context_count"])
    sites = np.empty((24, n, len(gp.names)), dtype="f4")
    mat = np.empty((len(row), len(gp.names)), dtype="f4")
    fields = {}
    times = {}
    for k, name in enumerate(gp.names):
        if name.startswith("TOPO_"):
            sites[:, :, k] = c[name]
            mat[:, k] = g[name][row, col]
        elif name == "NWP_SX_500M_10M":
            sx_col = k
        elif name.startswith("NWP_"):
            fields[name[4:]] = a[name]
            sites[:, :, k] = fields[name[4:]][:, :n]
        else:
            times[k] = a[name]
            sites[:, :, k] = times[k][:, None]
    az = sector(a)
    sites[:, :, sx_col] = c["sx"][np.arange(n), az[:, :n]]
    coords = (np.stack([row, col]) - 1.5) / 4
    addr = n + (row // 4) * 370 + col // 4
    dem = g["TOPO_DEM"]
    terrain = (
        g["TOPO_TPI_2000M"][row, col],
        g["TOPO_TPI_500M"][row, col],
        dem[row, col],
        angles(dem, row, col),
    )
    trees = (m[key + "_offset"], m[key + "_trees"])
    results = []
    stats = []
    for h in ix:
        context = gp.condition(sites[h], obs[h], "observed")
        for k, v in times.items():
            mat[:, k] = v[h]
        for name, f in fields.items():
            mat[:, gp.names.index("NWP_" + name)] = f[h, addr]
        mat[:, sx_col] = sx[az[h, addr], row, col]
        winds, direction = linear_weather(fields, h, n, row, col)
        winds["SX_500M_10M"] = sx[direction, row, col][None, :]
        smooth_fields = smooth({k: v[h, n:].reshape(265, 370) for k, v in fields.items()}, coords)
        rows = []
        edges = []
        for variant in VARIANTS:
            if variant != "replicated":
                for name, v in smooth_fields.items():
                    if variant == "all" or name in VECTORS:
                        mat[:, gp.names.index("NWP_" + name)] = v
                mat[:, sx_col] = winds["SX_500M_10M"][0]
            pred = gp.predict(context, mat)[0].astype("f4")
            if variant == "replicated" and base is not None:
                np.testing.assert_allclose(pred, base[h], atol=2e-5, rtol=0)
                pred = base[h]
            corrected = evaluate(trees, features(pred[None, :], winds, *terrain))[0].astype("f4")
            if variant == "replicated" and expected is not None:
                np.testing.assert_array_equal(corrected, expected[h])
            if probe is not None and variant == "all":
                probe(gp, context, mat, winds, terrain, trees)
            rows.append([pred[loc], corrected[loc]])
            if expected is not None:
                edges.append([jumps(pred), jumps(corrected)])
        results.append(rows)
        stats.append(edges)
    return np.asarray(results), np.asarray(stats)


def run(root, day, mode):
    cycle_id, _, key, control = CASES[day]
    cycle = root / "data" / f"cycle-{cycle_id}"
    post, weather = (sealed(cycle, k) for k in ("posterior", "cycle"))
    src = (cycle / "sources").read_text().splitlines()
    if len(src) != 6 or src[:4] != [SOURCE, HICAR, day + "T00", "24"] or src[5] != MODEL:
        raise ValueError("wrong posterior sources")
    station, model = [root / ("hybrid-" + SOURCE[:7]) / (k + ".npz") for k in src[4:]]
    grid = root / "hybrid/withhold-6033154/grid.npz"
    geo = root / "sek2020_v1/grid.npz"
    tree = Path(os.environ["TREE_FILE"])
    prior = root / "hybrid" / f"check-{LINEAR_JOBS[day]}"
    target = prior / "target.npz"
    files = (weather, station, model, grid)
    hashes = list(map(digest, files))
    if hashes[1:] != [src[4], MODEL, STATIC] or digest(geo) != GRID or digest(tree) != TREES:
        raise ValueError("changed predictors")
    gp = Frozen(model)
    with (
        np.load(post) as p,
        np.load(weather) as a,
        np.load(station) as c,
        np.load(grid) as g,
        np.load(tree) as m,
        np.load(geo) as b,
        np.load(target) as archive,
        np.load(sealed(prior, "sample")) as ref,
    ):
        if (
            list(p["inputs"][:4]) != hashes
            or p["policy"] != "observed"
            or p["sources_sha256"] != digest(cycle / "sources")
            or ref["revision"] != LINEAR_REV
            or ref["target_sha"] != digest(target)
            or ref["control_sha"] != control
            or archive["posterior_sha256"] != digest(post)
            or archive["weather"] != "linear"
            or ref["table_sha"] != TREES
        ):
            raise ValueError("changed baseline")
        ids = ref["ids"]
        use = np.isin(b["sites"], ids)
        np.testing.assert_array_equal(ids, m["ids"])
        np.testing.assert_array_equal(b["sites"][use], ids)
        np.testing.assert_array_equal(a["ids"], c["ids"])
        np.testing.assert_array_equal(p["context"], c["ids"])
        np.testing.assert_array_equal(ref["ending_utc"], a["ending_utc"])
        j, i = indices(p, dict(ids=ids, excluded=c["excluded"], e=b["sx"][use], n=b["sy"][use]))
        row, col, loc = patches(j, i)
        n = len(c["ids"])
        if len(ids) != 48 or n != 121 or len(set(c["ids"])) != n:
            raise ValueError("wrong split")
        np.testing.assert_array_equal(archive["support"][row, col], 1)
        base = archive["speed_m_s"][:, row, col]
        expected = archive["conditional"][:, row, col]
        np.testing.assert_array_equal(base[:, loc], ref["speed"])
        np.testing.assert_array_equal(expected[:, loc], ref["conditional"])
        ix = hours(mode)
        results, stats = predict_cells(
            gp, a, c, g, p, m, key, row, col, exposure(p), base, ix, patch=(loc, expected)
        )
        save(
            Path(day + ".npz"),
            ids=ids,
            ending_utc=a["ending_utc"][ix],
            variants=VARIANTS,
            speed=np.asarray(results),
            edges=np.asarray(stats),
            control=control,
            table=TREES,
            target=digest(target),
        )
        print(day, len(ix), len(row), "matched all GP and correction controls", flush=True)


if __name__ == "__main__":
    for date in [next(iter(CASES))] if sys.argv[2] == "pilot" else CASES:
        run(Path(sys.argv[1]), date, sys.argv[2])
