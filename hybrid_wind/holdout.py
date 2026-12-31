"""Matched wind predictions and observations on unseen hours and station IDs."""

from datetime import datetime
import json
import os
from pathlib import Path
import sys

import numpy as np

from .boundary import GRID
from .cell_intervals import predict
from .daily_product import sample_cycle, validate
from .portable import Frozen
from .produce import digest, period
from .replay import save
from .reserve import split_masks
from .splits import axis
from .variance import intervals

PLAN = "6613869112920fdb2d906673d133f29c9e43b851b6a5afe61c18165b53b143b6"
MODEL = "388939a5e1b750eaf5533776198f518150dbcacecb2432a0e30cc7685e2ca593"
SOURCE = "27e992e375b83fc085d659046c4973e984ca584c"


def station_values(folder, key, read, rows, cols):
    """Read selected parent-array positions, respecting each field's time chunks."""
    meta = json.loads((folder / key / "zarr.json").read_text())
    dims = meta["dimension_names"]
    shape = meta["shape"]
    sizes = meta["chunk_grid"]["configuration"]["chunk_shape"]
    if "station" in dims:
        d = dims.index("station")
        if shape[d] != sizes[d] or max(cols) >= sizes[d]:
            raise ValueError("unexpected station chunks")
    if dims == ["station"]:
        return np.broadcast_to(read(folder, key)[cols], (len(rows), len(cols)))
    if dims not in (["time"], ["time", "station"], ["station", "time"]):
        raise ValueError("unknown dimensions")
    d = dims.index("time")
    if min(rows) < 0 or max(rows) >= shape[d]:
        raise ValueError("invalid time range")
    bins, locations = np.divmod(rows, sizes[d])
    result = np.empty((len(rows), len(cols)), dtype=meta["data_type"])
    for number in np.unique(bins):
        use = bins == number
        idx = locations[use]
        if d == 1:
            result[use] = read(folder, key, 0, number)[np.ix_(cols, idx)].T
        elif len(dims) == 2:
            result[use] = read(folder, key, number)[np.ix_(idx, cols)]
        else:
            result[use] = read(folder, key, number)[idx, None]
    return result


def station_inputs(model, coords, ends):
    from analysis.wind2020.extract import B, chunk

    folder = B / "stations"
    x, y = [folder / f"{k}.zarr" for k in ("x", "y")]
    stations = chunk(y, "station")
    np.testing.assert_array_equal(stations, chunk(x, "station"))
    np.testing.assert_array_equal(
        chunk(folder / "y_test_target.zarr", "station"), coords["excluded"]
    )
    times = axis(y, chunk)
    np.testing.assert_array_equal(times, axis(x, chunk))
    requested = (ends - np.datetime64("2020-01-01T00")) // np.timedelta64(1, "h")
    if np.any(np.diff(times) <= 0):
        raise ValueError("unordered station timestamps")
    rows = np.searchsorted(times, requested)
    np.testing.assert_array_equal(times[rows], requested)
    context = chunk(folder / "y_test_context.zarr", "station")
    if (
        len(context) != 685
        or set(context) & set(coords["excluded"])
        or len(np.unique(stations)) != len(stations)
    ):
        raise ValueError("unexpected station split")
    for partition in ("train", "val_target", "val_context"):
        for prefix in ("x", "y"):
            data = folder / f"{prefix}_{partition}.zarr"
            _, safe = split_masks(requested, axis(data, chunk))
            if not safe.all() or set(coords["excluded"]) & set(chunk(data, "station")):
                raise ValueError("training or validation overlap")
    cols = np.array([list(stations).index(s) for s in np.r_[context, coords["ids"]]])
    f = np.stack([station_values(x, k, chunk, rows, cols) for k in model.names], axis=-1)
    obs = station_values(y, "WmeanH", chunk, rows, cols)
    if not np.isfinite(f).all() or np.isinf(obs).any():
        raise ValueError("invalid predictors or reports")
    return f, obs, context


def station_control(model, coords, ends, *, dated=None, buffered_only=False):
    f, obs, context = station_inputs(model, coords, ends)
    n = len(context)
    if buffered_only and dated is None:
        raise ValueError("missing exclusion mask")
    # Match the published MLWind point comparison including its noise convention.
    result = dict(
        obs=obs[:, n:],
        station_rea=f[:, n:, model.names.index("NWP_WSPEED_10M_AV")],
        tpi=f[0, n:, model.names.index("TOPO_TPI_2000M")],
        point_count=np.isfinite(obs[:, :n]).sum(1),
    )

    if not buffered_only:
        result["mlwind"] = np.stack(
            [
                model.predict(model.condition(a[:n], b[:n], "replay"), a[n:])[0]
                for a, b in zip(f, obs)
            ]
        )
    if dated is not None:
        ids, measurements, keep = dated
        cols = np.array([list(context).index(k) for k in ids])
        if (
            len(set(cols)) != len(cols)
            or measurements.shape != (len(ends), len(ids))
            or keep.shape != (len(ids),)
            or keep.dtype != bool
        ):
            raise ValueError("invalid dated point inputs")
        masks = [("buffered", keep)]
        if not buffered_only:
            masks.insert(0, ("dated", np.ones_like(keep)))
            result["observed"] = np.stack(
                [
                    model.predict(model.condition(a[:n], b[:n], "observed"), a[n:])[0]
                    for a, b in zip(f, obs)
                ]
            )
        for name, mask in masks:
            forecast = np.stack(
                [
                    model.predict(
                        model.condition(row[cols[mask]], reports[mask], "observed"), row[n:]
                    )
                    for row, reports in zip(f, measurements, strict=True)
                ]
            )
            result[name] = forecast[:, 0]
            if name == "dated":
                result["lower"], result["upper"] = intervals(model, forecast[:, 1], forecast[:, 2])
            elif buffered_only:
                result["mu"], result["sd"] = forecast[:, 1], forecast[:, 2]
        result["dated_count"] = np.isfinite(measurements).sum(1)
        result["buffered_count"] = np.isfinite(measurements[:, keep]).sum(1)
        result["different"] = (np.isfinite(measurements) & (measurements != obs[:, cols])).sum(1)
    return result


def planned_window(start, n):
    if start.minute or start.second or start.microsecond or start.tzinfo is not None:
        raise ValueError("expected whole UTC hours")
    if start.year == 2019 and start.hour == 0 and n == 24:
        return
    if (start.isoformat(timespec="hours"), n) not in {
        ("2020-02-11T00", 24),
        ("2020-07-15T00", 24),
        ("2019-01-01T00", 2),
        ("2023-01-01T00", 2),
        ("2023-01-01T00", 24),
    }:
        raise ValueError("unplanned window")


def run(root, cycle, block, start, n):
    planned_window(start, n)
    geo = root / "sek2020_v1/grid.npz"
    if digest(geo) != GRID:
        raise ValueError("unexpected grid")
    ends = np.array(period(start, n)[1:], dtype="datetime64[s]")
    with np.load(geo) as g:
        ids = np.array(os.environ["TEST_SITES"].split(","))
        keep = np.isin(g["sites"], ids)
        np.testing.assert_array_equal(g["sites"][keep], ids)
        if len(ids) != 48 or len(set(ids)) != 48:
            raise ValueError("unexpected targets")
        coords = dict(ids=ids, excluded=g["sites"], e=g["sx"][keep], n=g["sy"][keep])
    data, posterior = sample_cycle(cycle, coords, ends)
    winds, details, sha = validate(block, None, posterior, coords, ends, None)
    identity, manifest, _ = details
    sources = (cycle / "sources").read_text().splitlines()
    if (
        identity[:2] != tuple(sources[:2])
        or manifest["hicar"] != os.environ["HICAR_COMMIT"]
        or sources[0] != SOURCE
    ):
        raise ValueError("unexpected model revision")
    data.update(winds)
    data.update(predict(root, cycle, coords, posterior, data["gp"]))
    with np.load(posterior) as p:
        np.testing.assert_array_equal(data["loo_count"], p["context_count"])
        data.update(
            station_sha=p["inputs"][1], model_sha=p["inputs"][2], context_count=p["context_count"]
        )
    gp = Frozen(root / ("hybrid-" + sources[0][:7]) / (sources[5] + ".npz"))
    data.update(station_control(gp, coords, ends))
    save(
        Path("sample.npz"),
        **coords,
        **data,
        ending_utc=ends,
        product_sha=sha,
        posterior_sha=digest(posterior),
        source=sources[0],
    )
    print("verified", n, "hours and", len(ids), "stations")


if __name__ == "__main__":
    run(
        Path(sys.argv[1]),
        Path(sys.argv[2]),
        Path(sys.argv[3]),
        datetime.fromisoformat(sys.argv[4]),
        int(sys.argv[5]),
    )
