"""Run one restartable UTC block from closed hicarprep files and optional ML speeds."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from datetime import datetime, timedelta
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
from time import monotonic

import netCDF4 as nc
import numpy as np

from .analysis import Domain

START = datetime(2005, 1, 1)
STOP = datetime(2025, 1, 1)
HOUR = timedelta(hours=1)
FIELDS = {"speed": "wind_speed", "u": "eastward_wind", "v": "northward_wind"}


def period(start, n):
    if not (
        1 <= n <= 24
        and START <= start
        and start + n * HOUR <= STOP
        and (start - START) % HOUR == timedelta(0)
    ):
        raise ValueError("expected 1–24 whole hourly intervals in 2005–2024")
    return [start + i * HOUR for i in range(n + 1)]


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def quality(kind, target, hours):
    lag = np.zeros(len(hours), dtype="i1")
    counts = np.full(len(hours), 0 if kind == "diagnostic_only" else -1, dtype="i4")
    if kind in {"historical_mlwind", "withheld_mlwind", "conditional_trial", "bounded_trial"}:
        with np.load(target) as a:
            lag, counts = a["lag_fill"], a["context_count"]
            if (
                lag.shape != hours.shape
                or counts.shape != hours.shape
                or not np.isin(lag, [0, 1, 2]).all()
                or not np.issubdtype(counts.dtype, np.integer)
                or counts.min() < 1
                or counts.max() > len(np.unique(a["context"]))
                or (lag[hours == 1] == 0).any()
            ):
                raise ValueError("invalid historical station or lag metadata")
    return dict(lag_fill=lag.tolist(), context_count=counts.tolist())


def withheld_hash(target):
    with np.load(target) as a:
        if (
            len(np.unique(a["excluded"])) != 83
            or len(np.unique(a["context"])) != 685
            or set(a["excluded"]) & set(a["context"])
        ):
            raise ValueError("invalid exclusion")
        sha = str(a["withheld_sha256"])
        if not re.fullmatch("[0-9a-f]{64}", sha):
            raise ValueError("invalid withheld hash")
        return sha


def validate(path, signature, domain, hours, conditioned):
    with nc.Dataset(path) as f:
        if f.signature != signature or f.conditioning != conditioned:
            raise ValueError("wrong product provenance")
        for k in ["lag_fill", "context_count"]:
            np.testing.assert_array_equal(f[k][:], json.loads(signature)[k])
        np.testing.assert_array_equal(f["time"][:], hours)
        np.testing.assert_array_equal(f["time_bounds"][:], np.column_stack((hours - 1, hours)))
        np.testing.assert_array_equal(f["lat"][:], domain.lat)
        np.testing.assert_array_equal(f["lon"][:], domain.lon)
        for i in range(len(hours)):
            s, u, v = (f[k][i] for k in FIELDS)
            if (
                any(np.ma.is_masked(a) or not np.isfinite(a).all() for a in [s, u, v])
                or np.min(s) < 0
                or np.any(np.hypot(u, v) > s + 2e-5)
                or not 0 <= f["max_flux_error"][i] <= 1e-8
            ):
                raise ValueError(f"invalid hourly analysis {i}")


def write(path, signature, dom, hours, kind, paths, dates, targets, support):
    with nc.Dataset(path, "w") as f:
        f.signature = signature
        f.conditioning = kind
        f.method = "endpoint quadrature, 24 levels, incremental mass projection"
        if hasattr(dom, "forcing_method"):
            f.method += ", " + dom.forcing_method
            f.epsg = 2056
        f.createDimension("time", len(hours))
        f.createDimension("bounds", 2)
        flags = json.loads(signature)
        lag = f.createVariable("lag_fill", "i1", "time")
        lag.long_name = "replacement for missing preceding hour predictor"
        lag.flag_values = np.array([0, 1, 2], dtype="i1")
        lag.flag_meanings = "none current_hour following_hour"
        lag[:] = flags["lag_fill"]
        count = f.createVariable("context_count", "i4", "time")
        count.long_name = "reporting stations used in conditioning (-1 if unknown)"
        count[:] = flags["context_count"]
        t = f.createVariable("time", "i4", "time")
        t.units = "hours since 2005-01-01 00:00:00 UTC"
        t.calendar = "proleptic_gregorian"
        t.bounds = "time_bounds"
        t[:] = hours
        f.createVariable(t.bounds, "i4", ("time", "bounds"))[:] = np.column_stack(
            (hours - 1, hours)
        )
        for key in ["x", "y"]:
            a = getattr(dom, key)
            f.createDimension(key, len(a))
            coord = f.createVariable(key, "f8", key)
            coord.units = "m"
            coord[:] = a
        for key, units in [("lat", "degrees_north"), ("lon", "degrees_east")]:
            coord = f.createVariable(key, "f8", ("y", "x"))
            coord.units = units
            coord[:] = getattr(dom, key)
        z = f.createVariable("height", "f4")
        z.units = "m"
        z.positive = "up"
        z.standard_name = "height"
        z.assignValue(10)
        mask = f.createVariable("station_support", "f4", ("y", "x"), zlib=True, complevel=1)
        mask.long_name = "local multiplier on the 0.75 statistical speed increment"
        mask.units = "1"
        mask[:] = support
        for name, std in FIELDS.items():
            v = f.createVariable(name, "f4", ("time", "y", "x"), zlib=True, complevel=1)
            v.standard_name = std
            v.units = "m s-1"
            v.cell_methods = "time: mean"
            v.coordinates = "lat lon height"
        err = f.createVariable("max_flux_error", "f8", "time")
        err.units = "kg m-2 s-1"
        rows = hourly_fields(dom, paths, dates, targets, support, flags.get("workers", 1))
        for i, (date, out) in enumerate(rows):
            if date != dates[i + 1]:
                raise ValueError("out-of-order analysis")
            for name, value in out.items():
                f[name][i] = value


def segments(n, workers):
    if not 1 <= workers <= min(n, 6) or n > 24 or n % workers:
        raise ValueError("expected equal contiguous chunks")
    size = n // workers
    return [(i, i + size) for i in range(0, n, size)]


def bounded_target(base, gp, center):
    """Move the nominal 75% blend toward center without going past either target."""
    if any(
        v.shape != base.shape or not np.isfinite(v).all() or (v < 0).any()
        for v in (base, gp, center)
    ):
        raise ValueError("invalid bounded winds")
    desired = (4 * center.astype(float) - base) / 3
    return np.clip(desired, np.minimum(gp, center), np.maximum(gp, center))


def calculate(dom, paths, dates, targets, support):
    left = dom.load(paths[0], dates[0])
    for i, (p, d) in enumerate(zip(paths[1:], dates[1:])):
        t0 = monotonic()
        right = dom.load(p, d)
        if np.array_equal(left.u, right.u) and np.array_equal(left.v, right.v):
            raise ValueError("wind input is frozen")
        bounded = isinstance(targets, tuple)
        target = None if targets is None else targets[0][i] if bounded else targets[i]
        if target is not None and (bounded or np.any(support < 1)):
            base = (np.hypot(*dom.mesh.at10(left)) + np.hypot(*dom.mesh.at10(right))) * 0.5
            if bounded:
                target = bounded_target(base, target, targets[1][i])
            target = base + support * (target - base)
        out = dom.hour(left, right, target, 0.75 if target is not None else 0.0, increments=True)
        left = right
        print(
            d.isoformat(),
            round(out["speed"].mean(), 5),
            out["max_flux_error"],
            round(monotonic() - t0, 3),
            flush=True,
        )
        yield d, out


def direct_chunk(paths, dates, targets, support):
    from .block import DirectDomain

    dom = DirectDomain(paths[0].parent / "domain.nc")
    rows = []
    for d, out in calculate(dom, paths, dates, targets, support):
        # Only the three f4 surface fields and the f8 closure check leave a worker.
        rows.append((d, {k: v.astype("f4") if k in FIELDS else v for k, v in out.items()}))
    return rows


def hourly_fields(dom, paths, dates, targets, support, workers):
    if workers == 1:
        yield from calculate(dom, paths, dates, targets, support)
        return
    # Independent projections share an input endpoint, never a NetCDF writer.
    parts = segments(len(dates) - 1, workers)
    with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as pool:
        chunks = [
            pool.submit(direct_chunk, paths[a : b + 1], dates[a : b + 1], targets[a:b], support)
            for a, b in parts
        ]
        for future, (a, b) in zip(chunks, parts, strict=True):
            rows = future.result()
            if [d for d, _ in rows] != dates[a + 1 : b + 1]:
                raise ValueError("missing or duplicated analysis hour")
            yield from rows


def run(
    source,
    output,
    start,
    n,
    commit,
    hicar,
    target=None,
    *,
    diagnostic=False,
    direct=False,
    workers=1,
):
    if not all(re.fullmatch("[0-9a-f]{40}", x) for x in [commit, hicar]):
        raise ValueError("need both full source revisions")
    if diagnostic != (target is None):
        raise ValueError("choose a speed target or explicitly request diagnostic winds")
    dates = period(start, n)
    hours = np.array([(d - START) // HOUR for d in dates[1:]])
    suffix = ".npz" if direct else ".nc"
    paths = [source / d.strftime("%Y%m%dT%H%M%S" + suffix) for d in dates]
    if direct:
        from .block import DirectDomain

        for p in paths:
            if not p.with_suffix(".npz.ready").is_file():
                raise ValueError("unpublished direct endpoint")
    static = source / "domain.nc"
    kind = "diagnostic_only" if diagnostic else "station_speed"
    if target is not None:
        with np.load(target) as a:
            if "conditioning" in a:
                kind = str(a["conditioning"].item())
                if kind == "withheld_mlwind" and (not direct or n != 1 or "support" not in a):
                    raise ValueError("withheld targets require one aligned direct hour")
                if kind in {"conditional_trial", "bounded_trial"}:
                    if (
                        not direct
                        or "support" not in a
                        or not re.fullmatch("[0-9a-f]{64}", str(a["table_sha"]))
                    ):
                        raise ValueError("expected direct trial with calibration provenance")
                elif kind not in {"operational_mlwind", "historical_mlwind", "withheld_mlwind"}:
                    raise ValueError("unrecognized conditioning")
    if workers != 1:
        segments(n, workers)
        if not direct or kind != "historical_mlwind":
            raise ValueError("workers require direct historical conditioning")
    files = [static, *paths] + ([] if diagnostic else [target])
    if direct:
        files += [source / k for k in ("weights.nc", "donors.npy", "HHL.npy")]
    sig = json.dumps(
        dict(
            **({"workers": workers} if workers != 1 else {}),
            **({"forcing": "direct"} if direct else {}),
            **({"withheld_sha256": withheld_hash(target)} if kind == "withheld_mlwind" else {}),
            coordinator=commit,
            hicar=hicar,
            inputs=[digest(p) for p in files],
            first_hour=int(hours[0]),
            hours=n,
            kind=kind,
            **quality(kind, target, hours),
        ),
        sort_keys=True,
    )
    output.mkdir(exist_ok=True, parents=True)
    final = output / f"{start:%Y%m%dT%H}-{n:02d}h.nc"
    marker = final.with_suffix(".nc.ready")
    with final.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if marker.exists():
            if marker.read_text().strip() != digest(final):
                raise ValueError("published file checksum mismatch")
            with nc.Dataset(final) as f:
                if f.signature != sig:
                    raise ValueError("refuse to mix inputs, versions or conditioning")
            return "verified"
        dom = DirectDomain(static) if direct else Domain(static)
        support = np.full(dom.lat.shape, 0.0 if diagnostic else 1.0)
        targets = None
        if target is not None:
            with np.load(target) as a:
                np.testing.assert_array_equal(
                    a["ending_utc"], np.array(dates[1:], dtype="datetime64[s]")
                )
                if a["domain_sha256"].item() != dom.digest:
                    raise ValueError("target grid mismatch")
                if kind == "operational_mlwind" or (direct and "support" in a):
                    support = a["support"]
                    if support.shape != dom.lat.shape or not np.all(
                        (support >= 0) & (support <= 1)
                    ):
                        raise ValueError("support")
                if direct:
                    np.testing.assert_array_equal(support.astype("f4"), dom.support.astype("f4"))
                targets = a["speed_m_s"]
                if not np.isfinite(targets).all() or targets.min() < 0:
                    raise ValueError("invalid speed")
                if targets.shape != (n, *dom.lat.shape):
                    raise ValueError("target dimensions")
                if kind == "bounded_trial":
                    center = a["conditional"]
                    if (
                        center.shape != targets.shape
                        or not np.isfinite(center).all()
                        or center.min() < 0
                    ):
                        raise ValueError("invalid conditional trial speed")
                    targets = (targets, center)
        if not final.exists():
            tmp = final.with_suffix(".partial.nc")
            write(tmp, sig, dom, hours, kind, paths, dates, targets, support)
            validate(tmp, sig, dom, hours, kind)
            os.replace(tmp, final)
        else:
            validate(final, sig, dom, hours, kind)
        pending = marker.with_suffix(".partial.sha256")
        pending.write_text(digest(final) + "\n")
        os.replace(pending, marker)
    return "published"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("start", type=datetime.fromisoformat)
    parser.add_argument("n", type=int)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--hicar", required=True)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--direct", action="store_true")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--target", type=Path)
    group.add_argument("--diagnostic", action="store_true")
    t0 = monotonic()
    print(run(**vars(parser.parse_args())), round(monotonic() - t0, 3))
