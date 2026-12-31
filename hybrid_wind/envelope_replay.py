"""Replay uncertainty only for a verified day using its original inference inputs."""

from datetime import datetime
import json
import os
from pathlib import Path
import sys
from time import monotonic

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import inspect
from .boundary import GRID
from .daily import sealed
from .daily_product import indices
from .edges import binding, product
from .envelope import NAMES, store
from .joint import calibration, inference
from .history import predict
from .holdout import MODEL, SOURCE
from .produce import START, HOUR, digest
from .replay import save
from .retain_holdout import HICAR


def replay(root, archive, date, first, count, mode="separate"):
    start = datetime.strptime(date, "%Y-%m-%d")
    if not 0 <= first < first + count <= 24 or os.environ["HICAR_COMMIT"] != HICAR:
        raise ValueError("invalid selection or pin")
    hours = np.arange(first, first + count)
    path = product(archive, start)
    meta, identity = inspect(path)
    linked = binding(path, start)
    receipt = json.loads(path.with_suffix(".json").read_text())
    if (
        identity[:2] != (SOURCE, HICAR)
        or receipt["grid_sha256"] != identity[2]
        or meta["kind"] != "historical_mlwind"
        or meta.get("forcing") != "direct"
        or meta["hours"] != 24
        or meta["first_hour"] != (start - START) // HOUR + 1
        or meta["inputs"][26] != receipt["target_sha256"]
    ):
        raise ValueError("unexpected 10 m product")
    cycle = root / "data" / linked["cycle"]
    post, weather = (sealed(cycle, k) for k in ("posterior", "cycle"))
    code = root / ("hybrid-" + SOURCE[:7])
    stations = code / (receipt["station_sha256"] + ".npz")
    model = code / (MODEL + ".npz")
    grid = root / "hybrid/withhold-6033154/grid.npz"
    geo = root / "sek2020_v1/grid.npz"
    sha, key = calibration(start)
    table = Path(os.environ["REPO_ROOT"]) / (sha + ".npz")
    if (
        digest(post) != receipt["posterior_sha256"]
        or digest(weather) != linked["weather"]
        or digest(geo) != GRID
        or digest(table) != sha
        or not all(p.with_suffix(".npz.ready").is_file() for p in (stations, model, grid, table))
    ):
        raise ValueError("changed inference inputs")
    sites = np.array(os.environ["TEST_SITES"].split(","))
    with np.load(table) as t, np.load(geo) as g, np.load(post) as p, nc.Dataset(path) as f:
        if (
            p["policy"] != "observed"
            or f.epsg != 2056
            or len(sites) != 48
            or len(set(sites)) != 48
            or list(p["inputs"][1:3]) != [receipt["station_sha256"], MODEL]
            or p["exposure_sha256"] != receipt["exposure_sha256"]
        ):
            raise ValueError("wrong grid, network or model")
        ends = p["ending_utc"]
        np.testing.assert_array_equal(
            ends, np.datetime64(START) + field(f["time"]).astype("timedelta64[h]")
        )
        for k in ("x", "y", "context_count", "lag_fill"):
            np.testing.assert_array_equal(p[k], field(f[k]))
        np.testing.assert_array_equal(p["lag_fill"], ends == np.datetime64(START + HOUR))
        use = np.isin(g["sites"], sites)
        np.testing.assert_array_equal(g["sites"][use], sites)
        j, i = indices(p, dict(ids=sites, excluded=g["sites"], e=g["sx"][use], n=g["sy"][use]))
        mask = field(f["station_support"]) == 1
        if mask.sum() != 1372000 or not mask[j, i].all():
            raise ValueError("unexpected support")
        tick = monotonic()
        if mode == "joint":
            result = inference(weather, stations, model, grid, table, post, hours)
        elif mode == "separate":
            result = predict(weather, stations, model, grid, width_hours=hours, correction=t[key])
            np.testing.assert_array_equal(result["loo_count"], p["context_count"][hours])
        else:
            raise ValueError("unknown inference mode")
        elapsed = monotonic() - tick
        np.testing.assert_array_equal(
            result["identity"],
            [*p["inputs"], p["exposure_sha256"].item(), p["sources_sha256"].item(), "observed"],
        )
        np.testing.assert_array_equal(result["speed"], p["speed"][hours])
        print("matched GP cells, replay s", result["speed"].size, elapsed, flush=True)
        sig = json.dumps(
            dict(
                product=receipt["sha256"],
                receipt=linked["receipt"],
                grid=identity[2],
                posterior=receipt["posterior_sha256"],
                table=sha,
                fit=key,
                mode=mode,
                first=first,
                count=count,
                revision=os.environ["COORDINATOR_COMMIT"],
                hicar=HICAR,
            ),
            sort_keys=True,
        )
        output = Path("envelope.nc")
        timings = []
        for expected in (True, False):
            tick = monotonic()
            created, hashes, peak, checksum = store(output, f, hours, sig, result)
            timings.append(monotonic() - tick)
            if created != expected:
                raise ValueError("unexpected restart")
            print(
                "created, bytes, outward error, seconds",
                created,
                output.stat().st_size,
                peak,
                timings[-1],
            )

        def cells(v, ix):
            return np.stack([field(v, int(h))[j, i] for h in ix])

        with nc.Dataset(output) as saved:
            bounds = np.stack(
                [np.stack([saved[k][h].filled(np.nan)[j, i] for h in range(count)]) for k in NAMES]
            )
        save(
            Path("sample.npz"),
            ids=sites,
            ending_utc=ends[hours],
            signature=sig,
            checksum=checksum,
            hashes=hashes,
            bounds=bounds,
            hybrid=cells(f["speed"], hours),
            seconds=[elapsed, *timings],
            size=output.stat().st_size,
            peak=peak,
            counts=p["context_count"][hours],
            lag=p["lag_fill"][hours],
            **{k: result[k][:, j, i] for k in ("speed", "conditional", "lower", "upper")},
        )


if __name__ == "__main__":
    replay(
        Path(sys.argv[1]),
        Path(sys.argv[2]),
        sys.argv[3],
        int(sys.argv[4]),
        int(sys.argv[5]),
        *sys.argv[6:],
    )
