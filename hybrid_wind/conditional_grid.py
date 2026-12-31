"""Replay retained national analyses with only the statistical target changed."""

from datetime import datetime
import os
from pathlib import Path
import sys
from time import monotonic

import numpy as np
import netCDF4 as nc

from .analysis import field
from .audit import audit, inspect
from .boundary import GRID
from .daily import sealed
from .daily_product import indices, published
from .history import predict
from .holdout import MODEL, SOURCE
from .produce import digest, run, period, FIELDS, HOUR
from .replay import save
from .retain_holdout import HICAR

FOLDS = "a0884ae5f4a9ba41b549543005d3a39808fc2a391b753d1ec2cb46a147f6937f"
TRANSFER = "7c341062e0c6055132c1e69b0598e2bc6309554a445aaba40a3c1eaeb1f54ec2"
CASES = {
    "2020-02-11": (
        6033494,
        6033543,
        "q1",
        "f64c84ad7c38ac752cecbb26cdc1bb962f517023d680cbfeeb4cacbed362707c",
    ),
    "2020-07-15": (
        6033541,
        6033544,
        "q3",
        "486de22de7982d161cfd2954052c01c0cf5139c42ebfe677dad576215b723fff",
    ),
    "2023-01-01": (
        6034589,
        6034626,
        "table",
        "61fd2e89cb591538f49529854d2d76c2fb65b419d9f41d6b97552d7069ea968c",
    ),
}


def table_for(repo, day):
    key = CASES[day][2]
    sha = TRANSFER if key == "table" else FOLDS
    file = repo / (sha + ".npz")
    if not file.with_suffix(".npz.ready").is_file() or digest(file) != sha:
        raise ValueError("wrong calibration table")
    with np.load(file) as a:
        return a[key], sha


def hours(mode):
    if mode == "pilot":
        return np.array([1])
    if mode == "day":
        return np.arange(24)
    raise ValueError("expected pilot or day")


def prepare(root, date, ix):
    day = date.date().isoformat()
    cycle_id, block_id, _, expected = CASES[day]
    repo = Path(os.environ["REPO_ROOT"])
    table, sha = table_for(repo, day)
    cycle = root / "data" / f"cycle-{cycle_id}"
    block = root / "hybrid" / f"block-{block_id}"
    path, m, identity = published(block)
    target = block / "target.npz"
    post = sealed(cycle, "posterior")
    weather = sealed(cycle, "cycle")
    src = (cycle / "sources").read_text().splitlines()
    if (
        identity[:2] != (SOURCE, HICAR)
        or m["hours"] != 24
        or digest(path) != expected
        or digest(target) != m["inputs"][26]
        or src != [SOURCE, HICAR, day + "T00", "24", src[4], MODEL]
    ):
        raise ValueError("changed national control")
    grid = root / "hybrid/withhold-6033154/grid.npz"
    geo = root / "sek2020_v1/grid.npz"
    station, model = [root / ("hybrid-" + SOURCE[:7]) / (k + ".npz") for k in src[4:]]
    if digest(geo) != GRID or not all(
        p.with_suffix(".npz.ready").is_file() for p in [grid, station, model, target]
    ):
        raise ValueError("unverified model inputs")
    begin = monotonic()
    result = predict(weather, station, model, grid, width_hours=ix, correction=table)
    print("inference", monotonic() - begin, flush=True)
    sites = np.array(os.environ["TEST_SITES"].split(","))
    with (
        np.load(target) as old,
        np.load(post) as p,
        np.load(geo) as grid0,
        np.load(grid) as features,
    ):
        if (
            p["policy"] != "observed"
            or old["posterior_sha256"] != digest(post)
            or p["inputs"][1] != src[4]
            or p["inputs"][2] != MODEL
        ):
            raise ValueError("posterior mismatch")
        np.testing.assert_array_equal(
            result["identity"],
            [*p["inputs"], p["exposure_sha256"].item(), p["sources_sha256"].item(), "observed"],
        )
        np.testing.assert_array_equal(result["speed"], p["speed"][ix])
        np.testing.assert_array_equal(result["speed"], old["speed_m_s"][ix])
        np.testing.assert_array_equal(p["context"], old["context"])
        np.testing.assert_array_equal(result["loo_count"], old["context_count"][ix])
        np.testing.assert_array_equal(
            old["ending_utc"], np.array(period(date, 24)[1:], dtype="datetime64[s]")
        )
        use = np.isin(grid0["sites"], sites)
        if len(set(sites)) != 48 or len(sites) != 48:
            raise ValueError("invalid test locations")
        np.testing.assert_array_equal(grid0["sites"][use], sites)
        j, i = indices(
            p, dict(ids=sites, excluded=grid0["sites"], e=grid0["sx"][use], n=grid0["sy"][use])
        )
        np.testing.assert_array_equal(old["support"][j, i], 1)
        values = result["conditional"]
        if (
            not np.isfinite(values).all()
            or (values < 0).any()
            or not np.all(result["upper"] > result["lower"])
        ):
            raise ValueError("invalid statistical prediction")
        print(
            "matched GP cells", values.size, "trial range", values.min(), values.max(), flush=True
        )
        save(
            Path("target.npz"),
            conditioning="conditional_trial",
            speed_m_s=values,
            context=p["context"],
            support=old["support"],
            domain_sha256=old["domain_sha256"],
            posterior_sha256=digest(post),
            lag_fill=old["lag_fill"][ix],
            context_count=old["context_count"][ix],
            ending_utc=old["ending_utc"][ix],
            table_sha=sha,
            control_sha=expected,
        )
        sample = dict(
            ids=sites,
            ending_utc=old["ending_utc"][ix],
            control_sha=expected,
            table_sha=sha,
            tpi=features["TOPO_TPI_2000M"][j, i],
            **{key: result[key][:, j, i] for key in ["speed", "conditional", "lower", "upper"]},
        )
    return block, path, m, identity, sample, j, i


def replay(root, day, mode, revision, *, prepare_target=prepare, kind="conditional_trial"):
    date = datetime.fromisoformat(day)
    ix = hours(mode)
    block, reference, m, identity, sample, j, i = prepare_target(root, date, ix)
    start = date + int(ix[0]) * HOUR
    end = start + len(ix) * HOUR
    output = Path("result")
    target = Path("target.npz")
    tick = monotonic()
    for status in ("published", "verified"):
        if run(block, output, start, len(ix), revision, HICAR, target, direct=True) != status:
            raise ValueError("failed publication or retry")
    if not audit(output, start, end)["complete"]:
        raise ValueError("incomplete candidate")
    print("solve, retry and audit seconds", monotonic() - tick, flush=True)
    (marker,) = output.glob("*.nc.ready")
    result = marker.with_suffix("")
    trial, tid = inspect(result)
    if (
        tid != (revision, *identity[1:])
        or trial["kind"] != kind
        or trial["inputs"]
        != [
            m["inputs"][0],
            *m["inputs"][1 + int(ix[0]) : 3 + int(ix[-1])],
            digest(target),
            *m["inputs"][-3:],
        ]
    ):
        raise ValueError("changed solver inputs")
    with nc.Dataset(reference) as base, nc.Dataset(result) as new:
        for k in ["x", "y", "station_support"]:
            np.testing.assert_array_equal(field(base[k]), field(new[k]))
        for k in ["time", "context_count", "lag_fill"]:
            np.testing.assert_array_equal(field(base[k])[ix], field(new[k]))
        for label, f, positions in [("control", base, ix), ("trial", new, np.arange(len(ix)))]:
            for key in FIELDS:
                sample[label + "_" + key] = np.stack(
                    [field(f[key], int(k))[j, i] for k in positions]
                )
        sample["peak"] = np.array([field(new["speed"], k).max() for k in range(len(ix))])
        sample["residual"] = field(new["max_flux_error"])
        print("peak speed, residual", sample["peak"].max(), sample["residual"].max())
    save(
        Path("sample.npz"),
        **sample,
        revision=revision,
        product_sha=digest(result),
        target_sha=digest(target),
    )


if __name__ == "__main__":
    replay(Path(sys.argv[1]), sys.argv[2], sys.argv[3], os.environ["COORDINATOR_COMMIT"])
