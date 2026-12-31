"""Time the frozen national hourly loop on retained inputs, checking the archived output."""

from collections import defaultdict
from contextlib import ExitStack
from functools import wraps
import json
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch

import netCDF4 as nc
import numpy as np

# Run as a script with the frozen solver directory on PYTHONPATH.
from hybrid_wind import direct, solver
from hybrid_wind.block import DirectDomain
from hybrid_wind.produce import START, HOUR, digest, period, write


def timer(func, times, name):
    @wraps(func)
    def timed(*args, **kwargs):
        start = perf_counter()
        result = func(*args, **kwargs)
        times[name].append(perf_counter() - start)
        return result

    return timed


def run(block, n, mode="original", order="serial", source="retained"):
    from stream_probe import configure, live_reader, overlap

    device = mode == "gpu-balance"
    if source not in ("retained", "fresh") or order not in ("serial", "stream"):
        raise ValueError("unknown schedule")
    started = perf_counter()
    (marker,) = (block / "result").glob("*.nc.ready")
    original = marker.with_suffix("")
    if digest(original) != marker.read_text().strip() or not 1 <= n <= 24:
        raise ValueError("invalid time span or unverified reference")
    with nc.Dataset(original) as f:
        meta = json.loads(f.signature)
    if (meta["coordinator"], meta["hicar"], meta["hours"], meta["kind"], meta["forcing"]) != (
        "27e992e375b83fc085d659046c4973e984ca584c",
        "0294a983bcd7077d8f5ca605cce19d2755deed83",
        24,
        "historical_mlwind",
        "direct",
    ):
        raise ValueError("wrong frozen day")
    first = meta["first_hour"]
    dates = period(START + (first - 1) * HOUR, n)
    paths = [block / d.strftime("%Y%m%dT%H%M%S.npz") for d in dates]
    target = block / "target.npz"
    inputs = [
        block / "domain.nc",
        *paths,
        target,
        block / "weights.nc",
        block / "donors.npy",
        block / "HHL.npy",
    ]
    hashes = meta["inputs"][: n + 2] + meta["inputs"][26:]
    if list(map(digest, inputs)) != hashes:
        raise ValueError("changed inputs")
    with np.load(target) as f:
        targets = f["speed_m_s"][:n]
        support = f["support"]
    sample = Path("hourly.nc")
    if sample.exists():
        raise FileExistsError(sample)
    for name in ("context_count", "lag_fill"):
        meta[name] = meta[name][:n]
    meta.update(hours=n, inputs=hashes)
    times = defaultdict(list)
    with ExitStack() as stack:
        launch = perf_counter()
        if source == "fresh":
            wrap, check = live_reader(stack, block, dates, paths, hashes, order)
        dom = DirectDomain(inputs[0])
        np.testing.assert_array_equal(dom.support.astype("f4"), support)
        configure(stack, dom, "gpu" if device else mode)
        for parent, attr in [
            (DirectDomain, "load"),
            (type(dom.op), "apply"),
            (direct, "interpolate"),
            (DirectDomain, "hour"),
            (solver.Terrain, "balance"),
            (solver, "project"),
        ]:
            stack.enter_context(
                patch.object(parent, attr, timer(getattr(parent, attr), times, attr))
            )
        if device:
            from device_balance import enable

            enable(stack, dom)
        if source == "fresh":
            wrap(dom)
        if order == "stream":
            overlap(stack, dom, paths, dates)
        begin = perf_counter()
        write(
            sample,
            json.dumps(meta),
            dom,
            first + np.arange(n),
            meta["kind"],
            paths,
            dates,
            targets,
            support,
        )
        if source == "fresh":
            check()
    end = perf_counter()
    print(source, "domain_to_close", round(end - launch, 3), flush=True)
    print(
        mode,
        order,
        "setup",
        round(begin - started, 3),
        "write_including_compute",
        round(end - begin, 3),
        "initial_load",
        round(times["load"][0], 3),
        flush=True,
    )
    with nc.Dataset(original) as ref, nc.Dataset(sample) as test:
        if len(ref.variables) != 14 or set(test.variables) != set(ref.variables):
            raise ValueError("different variables")
        changes = {}
        for k, v in test.variables.items():
            expected = ref[k][:n] if v.dimensions[:1] == ("time",) else ref[k][:]
            if device:
                from device_balance import compare_field

                changes[k] = compare_field(k, expected, v[:])
            else:
                np.testing.assert_array_equal(v[:], expected)
        if device:
            print("changed values and max absolute differences", changes)
            print("maximum residual", test["max_flux_error"][:].max())
        else:
            print("exact variables", len(test.variables), dates[0], n)
    for k, ratio, skip in [
        ("load", 1, 1),
        ("apply", 3, 3),
        ("interpolate", 3, 3),
        ("hour", 1, 0),
        ("balance", 2, 0),
        ("project", 2, 0),
    ]:
        if len(times[k]) != n * ratio + skip:
            raise ValueError(f"unexpected call count for {k}")
        print(k, np.asarray(times[k][skip:]).reshape(n, ratio).sum(1).round(4).tolist())


if __name__ == "__main__":
    run(Path(sys.argv[1]), int(sys.argv[2]), *sys.argv[3:])
