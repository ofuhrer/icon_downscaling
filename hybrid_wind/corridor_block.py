"""Run private candidate blocks directly from prepared weather and 3D wind endpoints."""

from datetime import datetime
import json
import os
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import inspect, audit
from .checkpoint import restore
from .corridor_baseline import SAMPLES
from .corridor_grid import STATIC, TREES
from .corridor_maps import checked_maps, identity, NAMES
from .corridor_readback import JOBS
from .daily import sealed
from .daily_product import published
from .envelope import store
from .history import predict, directional_hours
from .holdout import MODEL, SOURCE
from .joint import table_key, calibration
from .produce import digest, run, period, HOUR, START
from .replay import save
from .retain_holdout import HICAR

CASES = {
    "2005-01-01": (
        6034304,
        6034339,
        "ed094654414ed672347e06841f5eb0a4154d59762bbf5dc53c89573ed3cbf0c4",
    ),
    "2023-01-01": (
        6034589,
        6034626,
        "61fd2e89cb591538f49529854d2d76c2fb65b419d9f41d6b97552d7069ea968c",
    ),
    "2024-12-31": (
        6035151,
        6035152,
        "7754e51b7c2c1d6eebf451eec7703d6ebcefd5a5ffe23601f9feef84a46d2ef3",
    ),
}
EXPOSURE = "b0fb733cfe3bbfe78f3c439aad187fc4b80e5875f92f32aab8511a0972ac20f9"


def targets(inputs, table, block, date, ix, rev, *, folder=Path(".")):
    cycle = inputs[0].parent
    domain = block / "domain.nc"
    with (
        np.load(folder / "candidate.npz") as p,
        np.load(inputs[0]) as a,
        np.load(inputs[1]) as c,
        np.load(inputs[3]) as g,
        nc.Dataset(domain) as f,
    ):
        src = [*map(digest, inputs), EXPOSURE, digest(cycle / "sources"), "observed"]
        key = identity(table_key(a["ending_utc"], table, src), rev)
        np.testing.assert_array_equal(p["identity"], key)
        np.testing.assert_array_equal(p["context"], c["ids"])
        np.testing.assert_array_equal(p["ending_utc"], a["ending_utc"][ix])
        np.testing.assert_array_equal(
            p["ending_utc"], np.array(period(date, 24)[1:])[ix].astype("datetime64[s]")
        )
        t = np.searchsorted(c["ending_utc"], p["ending_utc"])
        np.testing.assert_array_equal(c["ending_utc"][t], p["ending_utc"])
        np.testing.assert_array_equal(p["context_count"], np.isfinite(c["y"][t]).sum(1))
        np.testing.assert_array_equal(
            p["lag_fill"] != 0, p["ending_utc"] == np.datetime64(START + HOUR)
        )
        if f.epsg != 2056 or f.predictors_sha256 != STATIC:
            raise ValueError("incompatible 250 m domain")
        for axis in ("x", "y"):
            np.testing.assert_array_equal(field(f[axis]), g[axis])
        support = field(f["support"]).astype("f4")
        result = {k: np.empty((len(ix), *support.shape), dtype="f4") for k in NAMES}
        for i, when in enumerate(p["ending_utc"]):
            payload = restore(folder / "maps", when, key, (len(NAMES), *support.shape))
            if payload is None:
                raise ValueError("missing candidate maps")
            for name, data in zip(NAMES, checked_maps(payload), strict=True):
                result[name][i] = data
        save(
            Path("target.npz"),
            conditioning="bounded_trial",
            weather="all",
            speed_m_s=result.pop("speed"),
            conditional=result.pop("directional"),
            support=support,
            domain_sha256=digest(domain),
            table_sha=TREES,
            recipe=key,
            **{k: p[k] for k in ("ending_utc", "context", "context_count", "lag_fill")},
        )
        print(
            "hours, reports and lag flags",
            p["ending_utc"][[0, -1]],
            p["context_count"],
            p["lag_fill"],
            flush=True,
        )
    return key, result


def check(block, wind, day, ix, hashes, rev):
    ref, original, ident = published(block)
    meta, key = inspect(wind)
    count = len(ix)
    if (
        key != (rev, *ident[1:])
        or ident[:2] != (SOURCE, HICAR)
        or digest(ref) != CASES[day][2]
        or meta["kind"] != "bounded_trial"
        or meta["hours"] != count
        or meta["inputs"]
        != [
            original["inputs"][0],
            *original["inputs"][1 + ix[0] : 3 + ix[-1]],
            digest(Path("target.npz")),
            *original["inputs"][-3:],
        ]
    ):
        raise ValueError("mismatched forcing or calendar")
    with nc.Dataset(ref) as f, nc.Dataset(wind) as g:
        for k in ("x", "y", "station_support", "time", "lag_fill", "context_count"):
            data = field(f[k])
            np.testing.assert_array_equal(
                data if data.ndim != 1 or k in ("x", "y") else data[list(ix)], field(g[k])
            )
        print("verified forcing, peak residual", field(g["max_flux_error"]).max(), flush=True)
    if day in JOBS:
        folder = block.parent / f"check-{JOBS[day]}"
        (other,) = (folder / "result").glob("*.nc")
        sample = sealed(folder, "sample")
        with np.load(sample) as s, np.load(sealed(folder, "evidence")) as e:
            if (
                digest(sample) != SAMPLES[day]
                or s["product_sha"] != digest(other)
                or e["sample"] != digest(sample)
            ):
                raise ValueError("unverified candidate reference")
            np.testing.assert_array_equal(e["hashes"][ix], hashes)
        with nc.Dataset(other) as f, nc.Dataset(wind) as g:
            if set(f.variables) != set(g.variables) or len(g.variables) != 14:
                raise ValueError("changed wind layout")
            for k, v in g.variables.items():
                if v.dimensions[:1] == ("time",):
                    for i, h in enumerate(ix):
                        np.testing.assert_array_equal(f[k][h], v[i])
                else:
                    np.testing.assert_array_equal(f[k][:], v[:])
        print("reproduced all 14 variables and both packed limits", flush=True)


def produce(root, day, offset, count):
    ix = directional_hours((offset, count), 24)
    rev = os.environ["COORDINATOR_COMMIT"]
    cycle_id, block_id, _ = CASES[day]
    cycle = root / f"data/cycle-{cycle_id}"
    block = root / f"hybrid/block-{block_id}"
    date = datetime.fromisoformat(day)
    start = date + offset * HOUR
    src = (cycle / "sources").read_text().splitlines()
    if len(src) != 6 or src[:4] != [SOURCE, HICAR, day + "T00", "24"] or src[-1] != MODEL:
        raise ValueError("incorrect weather day")
    repo = root / ("hybrid-" + SOURCE[:7])
    inputs = [
        sealed(cycle, "cycle"),
        repo / (src[4] + ".npz"),
        repo / (MODEL + ".npz"),
        root / "hybrid/withhold-6033154/grid.npz",
    ]
    if (
        not all(p.with_suffix(".npz.ready").is_file() for p in inputs)
        or digest(inputs[1]) != src[4]
    ):
        raise ValueError("unpublished or changed inputs")
    table = root / "hybrid-f65469e" / (calibration(date)[0] + ".npz")
    predict(
        *inputs,
        joint_table=table,
        directional_trees=Path(os.environ["TREE_FILE"]),
        directional_window=(offset, count),
    )
    key, stats = targets(inputs, table, block, date, ix, rev)
    dest = Path("result")
    target = Path("target.npz")
    for state in ("published", "verified"):
        if run(block, dest, start, count, rev, HICAR, target, direct=True) != state:
            raise ValueError("failed wind publication or repeat")
    if not audit(dest, start, start + count * HOUR)["complete"]:
        raise ValueError("incomplete wind block")
    (wind,) = dest.glob("*.nc")
    sig = json.dumps(dict(wind=digest(wind), target=digest(target), recipe=key), sort_keys=True)
    with nc.Dataset(wind) as w:
        args = Path("limits.nc"), w, np.arange(count), sig, stats
        first = store(*args)
        again = store(*args)
        if not first[0] or again[0] or first[-1] != again[-1]:
            raise ValueError("failed limit retry")
        np.testing.assert_array_equal(first[1], again[1])
    check(block, wind, day, ix, first[1], rev)
    print("closed wind and limits", digest(wind), first[-1], flush=True)


if __name__ == "__main__":
    produce(Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
