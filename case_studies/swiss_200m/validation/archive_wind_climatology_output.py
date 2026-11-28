#!/usr/bin/env python3
"""Publish a verified compact archive from a completed hourly wind segment."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import fcntl
import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import netCDF4
import numpy as np

from compact_wind_climatology_output import sha256
from validate_wind_climatology_output import HEIGHTS_M, VARIABLES, times


HORIZONTAL = ("lat_y", "lon_x")
DIAGNOSTICS = ("psfc", "taix", "hus2m", "ustar", "sfc_Ri", "hpbl")
COORDINATES = ("lat", "lon", "time", "height_agl")
PACKED_FILL = -32768
THRESHOLDS_MS = (3.0, 12.0, 25.0)


def grid_digest(latitude, longitude) -> str:
    digest = hashlib.sha256()
    for coordinate in (latitude, longitude):
        if np.ma.getmaskarray(coordinate).any() or not np.isfinite(coordinate).all():
            raise ValueError("missing or nonfinite grid coordinates")
        values = np.ascontiguousarray(coordinate, dtype="<f4")
        digest.update(np.array(values.shape, dtype="<i8").tobytes())
        digest.update(values.tobytes())
    return digest.hexdigest()


def utc_hour(value: datetime) -> datetime:
    base = value.replace(minute=0, second=0, microsecond=0)
    nearest = base + timedelta(hours=1) if (value - base).total_seconds() >= 1800 else base
    if abs((value - nearest).total_seconds()) > 0.5:
        raise ValueError(f"non-hourly record {value.isoformat()}")
    return nearest


def slab_indices(variable, source_records):
    for destination, source in enumerate(source_records):
        if "height_agl" in variable.dimensions:
            for height in range(variable.shape[1]):
                yield (source, height), (destination, height)
        else:
            yield (source,), (destination,)


def selected_values(variable, index, keep):
    values = np.ma.asarray(variable[index])
    mask = np.ma.getmaskarray(values) | ~keep
    data = np.ma.getdata(values)
    if not np.isfinite(data[~mask]).all():
        raise ValueError(f"{variable.name}{index}: nonfinite retained values")
    return data, mask


def encode(data, mask, step: float):
    codes = np.rint(data[~mask].astype(np.float64) / step)
    if np.any((codes <= PACKED_FILL) | (codes > np.iinfo(np.int16).max)):
        raise ValueError("wind values exceed the representable int16 range")
    packed = np.full(data.shape, PACKED_FILL, dtype=np.int16)
    packed[~mask] = codes.astype(np.int16)
    return packed


def copy_variable(dst, source, dimensions, *, deflate, step=0.0):
    attributes = dict(source.__dict__)
    fill = attributes.pop("_FillValue", None)
    if step:
        for name in ("missing_value", "valid_range", "valid_min", "valid_max"):
            attributes.pop(name, None)
        attributes.update(scale_factor=np.float64(step), add_offset=np.float64(0.0))
        fill = np.int16(PACKED_FILL)
    chunks = {}
    if dimensions[-2:] == HORIZONTAL:
        chunks["chunksizes"] = tuple(
            min(256, len(dst.dimensions[dim])) if dim in HORIZONTAL else 1
            for dim in dimensions
        )
    variable = dst.createVariable(
        source.name, "i2" if step else source.dtype, dimensions,
        fill_value=fill, zlib=True, complevel=deflate, shuffle=True, **chunks,
    )
    variable.setncatts(attributes)
    return variable


def convert_file(source: Path, output: Path, keep, grid_sha: str, step: float,
                 diagnostic_hours: int, deflate: int) -> dict:
    with netCDF4.Dataset(source) as raw, netCDF4.Dataset(output, "w") as packed:
        if (raw["lat"].shape != keep.shape
                or grid_digest(raw["lat"][:], raw["lon"][:]) != grid_sha):
            raise ValueError(f"{source}: grid coordinates do not match the archive mask")
        if not np.array_equal(raw["height_agl"][:], HEIGHTS_M):
            raise ValueError(f"{source}: unexpected AGL heights")
        unsupported = set(raw.variables) - set((*COORDINATES, *VARIABLES, *DIAGNOSTICS))
        if unsupported:
            raise ValueError(f"{source}: unexpected output variables {sorted(unsupported)}")
        hours = [utc_hour(value) for value in times(raw)]
        diagnostic_records = [i for i, value in enumerate(hours) if value.hour % diagnostic_hours == 0]
        packed.setncatts(raw.__dict__)
        packed.setncatts({
            "archive_grid_sha256": grid_sha,
            "archive_wind_packing_step_ms": step,
            "archive_diagnostic_cadence_hours": diagnostic_hours,
        })
        for dim, size in raw.dimensions.items():
            packed.createDimension(dim, len(size))
        packed.createDimension("diagnostic_time", len(diagnostic_records))
        for name in COORDINATES:
            coordinate = raw[name]
            copy_variable(packed, coordinate, coordinate.dimensions, deflate=deflate)[:] = coordinate[:]
        diagnostic_time = packed.createVariable("diagnostic_time", raw["time"].dtype, ("diagnostic_time",))
        diagnostic_time.setncatts(raw["time"].__dict__)
        diagnostic_time[:] = raw["time"][diagnostic_records]
        mask = packed.createVariable(
            "archive_mask", "i1", HORIZONTAL, zlib=True, complevel=deflate, shuffle=True
        )
        mask.long_name = "spatial coverage of the wind archive"
        mask.flag_values = np.array([0, 1], dtype=np.int8)
        mask.flag_meanings = "outside_archive inside_archive"
        mask[:] = keep
        for name in (*VARIABLES, *DIAGNOSTICS):
            original = raw[name]
            if original.dimensions not in (
                ("time", *HORIZONTAL), ("time", "height_agl", *HORIZONTAL),
            ):
                raise ValueError(f"{name}: unsupported dimension order {original.dimensions}")
            is_wind = name in VARIABLES
            axis = "time" if is_wind else "diagnostic_time"
            variable = copy_variable(
                packed, original, (axis, *original.dimensions[1:]),
                deflate=deflate, step=step if is_wind else 0.0,
            )
            variable.coordinates = f"{axis} lat lon" + (
                " height_agl" if "height_agl" in original.dimensions else ""
            )
            records = range(len(hours)) if is_wind else diagnostic_records
            if step and is_wind:
                variable.set_auto_maskandscale(False)
            for src, dst in slab_indices(original, records):
                data, masked = selected_values(original, src, keep)
                variable[dst] = (
                    encode(data, masked, step) if step and is_wind
                    else np.ma.array(data, mask=masked, copy=False)
                )

    maxima = {}
    crossings = {}
    maximum_direction_error = 0.0
    with netCDF4.Dataset(source) as raw, netCDF4.Dataset(output) as archived:
        if not np.array_equal(archived["archive_mask"][:], keep):
            raise ValueError("archive mask changed during write")
        for name in COORDINATES:
            if not np.array_equal(archived[name][:], raw[name][:]):
                raise ValueError(f"{name}: archive coordinate differs")
        if not np.array_equal(archived["diagnostic_time"][:], raw["time"][diagnostic_records]):
            raise ValueError("archive diagnostic timestamps differ")
        for name in (*VARIABLES, *DIAGNOSTICS):
            original, decoded = raw[name], archived[name]
            is_wind = name in VARIABLES
            records = range(len(hours)) if is_wind else diagnostic_records
            maximum = 0.0
            threshold_counts = dict.fromkeys(THRESHOLDS_MS, 0)
            for src, dst in slab_indices(original, records):
                data, masked = selected_values(original, src, keep)
                values = decoded[dst]
                if not np.array_equal(np.ma.getmaskarray(values), masked):
                    raise ValueError(f"{name}{src}: archive changed the expected missing mask")
                valid = ~masked
                before, after = data[valid], np.asarray(values)[valid]
                if not np.isfinite(after).all():
                    raise ValueError(f"{name}{src}: nonfinite archived values")
                maximum = max(maximum, float(np.max(np.abs(before - after), initial=0)))
                if name.startswith("wind_speed"):
                    for threshold in THRESHOLDS_MS:
                        threshold_counts[threshold] += int(np.count_nonzero(
                            (before.astype(np.float64) >= threshold) != (after >= threshold)
                        ))
                if name in ("u_agl_mean_1h", "u10m_mean_1h"):
                    other = "v" + name[1:]
                    v0, v1 = raw[other][src], archived[other][dst]
                    joint = valid & ~np.ma.getmaskarray(v0) & ~np.ma.getmaskarray(v1)
                    u0, u1 = data[joint], np.asarray(values)[joint]
                    v0, v1 = np.asarray(v0)[joint], np.asarray(v1)[joint]
                    strong = np.hypot(u0, v0) >= 2.5
                    u0, u1, v0, v1 = (value[strong].astype(np.float64) for value in (u0, u1, v0, v1))
                    error = np.abs(np.degrees(np.arctan2(u0*v1 - v0*u1, u0*u1 + v0*v1)))
                    maximum_direction_error = max(maximum_direction_error, float(np.max(error, initial=0)))
            if maximum > (step / 2 + 1e-10 if is_wind and step else 0):
                raise ValueError(f"{name}: decoded error {maximum} exceeds its precision contract")
            maxima[name] = maximum
            if name.startswith("wind_speed"):
                crossings[name] = threshold_counts
        angle_bound = math.degrees(math.asin(min(1.0, math.sqrt(2) * step / 5)))
        if maximum_direction_error > angle_bound + 1e-9:
            raise ValueError("decoded vector direction exceeds its rounding bound")
    return {
        "hours": [value.isoformat() for value in hours],
        "diagnostic_hours": [hours[index].isoformat() for index in diagnostic_records],
        "max_abs_error": maxima,
        "max_direction_error_degrees_at_2p5_ms": maximum_direction_error,
        "threshold_crossing_cells": crossings,
    }


def publish(attempt, destination, mask_path, *, step, diagnostic_hours, deflate):
    report_path = attempt / "segment.json"
    report = json.loads(report_path.read_text())
    if (report.get("status") != "complete" and not (attempt / "segment.complete").is_file()
            or report.get("output_profile") != "wind_climatology"):
        raise ValueError("the source must be a validated wind_climatology segment")
    options = {
        "segment_report_sha256": sha256(report_path), "mask_sha256": sha256(mask_path),
        "wind_step_ms": step, "diagnostic_cadence_hours": diagnostic_hours, "deflate": deflate,
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.with_name(f".{destination.name}.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ready = destination / "archive.ready"
        if destination.exists():
            receipt = json.loads((destination / "archive.json").read_text())
            if receipt.get("options") != options or receipt.get("status") != "validated":
                raise ValueError(f"{destination}: existing archive has different provenance")
            if not ready.is_file():
                for filename, info in receipt["files"].items():
                    if sha256(destination / filename) != info["archive_sha256"]:
                        raise ValueError(f"{filename}: cannot recover archive ready marker")
                ready.touch()
            return receipt
        files = sorted((attempt / "output").glob("*.nc"))
        if not files or len(files) != report["output_files"]:
            raise ValueError("source file count differs from the completed segment")
        with netCDF4.Dataset(mask_path) as mask:
            values = mask["archive_mask"][:]
            if values.ndim != 2 or np.ma.getmaskarray(values).any() or not np.isin(values, [0, 1]).all():
                raise ValueError("invalid archive mask")
            keep = np.asarray(values, dtype=bool)
            if not keep.any():
                raise ValueError("archive mask is empty")
            grid_sha = mask.grid_sha256
            boundary = mask.boundary_source
            buffer_m = float(mask.buffer_m)

        started = perf_counter()
        with TemporaryDirectory(prefix=f".{destination.name}.partial-", dir=destination.parent) as temporary:
            stage = Path(temporary)
            inventory = {}
            for source in files:
                archived = stage / source.name
                details = convert_file(source, archived, keep, grid_sha, step, diagnostic_hours, deflate)
                inventory[source.name] = {
                    **details,
                    "source_bytes": source.stat().st_size, "archive_bytes": archived.stat().st_size,
                    "source_sha256": sha256(source), "archive_sha256": sha256(archived),
                }
            hours = [hour for item in inventory.values() for hour in item["hours"]]
            start = datetime.fromisoformat(report["start"]).replace(tzinfo=timezone.utc)
            end = datetime.fromisoformat(report.get("model_end", report["end"])).replace(tzinfo=timezone.utc)
            count = report["output_times"]
            expected = [(end - timedelta(hours=count - 1 - i)).isoformat() for i in range(count)]
            if hours != expected or datetime.fromisoformat(hours[0]) not in (start, start + timedelta(hours=1)):
                raise ValueError("archive times differ from the completed segment")
            receipt = {
                "status": "validated", "schema_version": 1, "options": options,
                "boundary_source": boundary, "buffer_m": buffer_m,
                "grid_sha256": grid_sha, "retained_cells": int(keep.sum()), "grid_cells": keep.size,
                "files": inventory, "seconds": perf_counter() - started,
            }
            (stage / "archive.json").write_text(json.dumps(receipt, indent=2) + "\n")
            stage.rename(destination)
        ready.touch()
        return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attempt", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--mask", type=Path, required=True)
    parser.add_argument("--wind-step-ms", type=float, default=0.01)
    parser.add_argument("--diagnostic-hours", type=int, default=6)
    parser.add_argument("--deflate", type=int, default=1)
    args = parser.parse_args()
    if (not math.isfinite(args.wind_step_ms) or args.wind_step_ms < 0
            or args.diagnostic_hours not in (1, 2, 3, 4, 6, 8, 12, 24)
            or args.deflate not in range(1, 10)):
        parser.error("require a non-negative wind step, UTC cadence dividing 24, and deflate 1–9")
    receipt = publish(
        args.attempt, args.destination, args.mask, step=args.wind_step_ms,
        diagnostic_hours=args.diagnostic_hours, deflate=args.deflate,
    )
    print(json.dumps({
        "bytes": sum(item["archive_bytes"] for item in receipt["files"].values()),
        "input_bytes": sum(item["source_bytes"] for item in receipt["files"].values()),
        "retained_cells": receipt["retained_cells"],
        "seconds": receipt["seconds"],
    }, indent=2))


if __name__ == "__main__":
    main()
