#!/usr/bin/env python3
"""Validate HICAR hourly wind statistics and continuous/restart equivalence."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

import netCDF4
import numpy as np


AGL_VARIABLES = (
    "u_agl_mean_1h",
    "v_agl_mean_1h",
    "wind_speed_agl_mean_1h",
    "wind_speed_agl_10min_max_1h",
)
SURFACE_VARIABLES = (
    "u10m_mean_1h",
    "v10m_mean_1h",
    "wind_speed_10m_mean_1h",
    "wind_speed_10m_10min_max_1h",
)
VARIABLES = AGL_VARIABLES + SURFACE_VARIABLES
HEIGHTS_M = np.asarray((50, 75, 100, 125, 150, 200, 250), dtype=float)
TIME_TOLERANCE_SECONDS = 0.5
# Packing in 0.01 m/s steps can shift each component and the scalar speed by
# 0.005 m/s. Allow for their combined error and float32 accumulation roundoff.
WIND_INVARIANT_WARNING_M_S = 0.02
WIND_INVARIANT_BLOCK_M_S = 0.25
DRY_AIR_GAMMA_R = 1.4 * 287.05


def atomic_json_dump(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=path.parent, delete=False) as stream:
        json.dump(payload, stream, indent=2, sort_keys=True)
        stream.write("\n")
        temporary = Path(stream.name)
    temporary.replace(path)


def times(dataset: netCDF4.Dataset) -> list[datetime]:
    variable = dataset.variables["time"]
    decoded = netCDF4.num2date(
        variable[:],
        units=variable.units,
        calendar=getattr(variable, "calendar", "standard"),
        only_use_cftime_datetimes=False,
        only_use_python_datetimes=True,
    )
    return [
        value.replace(tzinfo=timezone.utc)
        if value.tzinfo is None
        else value.astimezone(timezone.utc)
        for value in decoded
    ]


def time_slice(variable: netCDF4.Variable, index: int) -> np.ma.MaskedArray:
    selection: list[object] = [slice(None)] * variable.ndim
    selection[variable.dimensions.index("time")] = index
    return np.ma.asarray(variable[tuple(selection)])


def equivalent(left: np.ma.MaskedArray, right: np.ma.MaskedArray) -> bool:
    left_mask = np.ma.getmaskarray(left)
    right_mask = np.ma.getmaskarray(right)
    if not np.array_equal(left_mask, right_mask):
        return False
    valid = ~left_mask
    return np.array_equal(np.asarray(left)[valid], np.asarray(right)[valid])


def validate_file(
    path: Path, *, cold_start: bool = True, minimum_records: int = 2, core_only: bool = False,
    maximum_mach: float | None = None,
) -> tuple[dict, list[datetime]]:
    """Check the mask and physical invariants of every hourly record."""
    failures: list[str] = []
    warnings: list[str] = []
    first_missing = {}
    terminal_finite_fraction = {}
    invariant_counts = {}
    maxima = {"wind10m_10min_max_ms": 0.0, "wind50m_10min_max_ms": 0.0}
    peak_mach = 0.0
    with netCDF4.Dataset(path) as dataset:
        required = {"time", "height_agl", *VARIABLES}
        if maximum_mach is not None:
            required.add("taix")
        missing = sorted(required - set(dataset.variables))
        if missing:
            return {"path": str(path.resolve()), "failures": [f"missing variables: {missing}"]}, []
        decoded = times(dataset)
        if len(decoded) < minimum_records:
            failures.append(f"fewer than {minimum_records} output records")
        for value in decoded:
            seconds = (value.hour * 3600 + value.minute * 60 + value.second
                       + value.microsecond / 1.0e6)
            remainder = seconds % 3600.0
            if min(remainder, 3600.0 - remainder) > TIME_TOLERANCE_SECONDS:
                failures.append(f"{value.isoformat()}: timestamp is not on a whole UTC hour")
        if any(
            abs((later - earlier).total_seconds() - 3600.0) > TIME_TOLERANCE_SECONDS
            for earlier, later in zip(decoded, decoded[1:])
        ):
            failures.append("output cadence is not exactly hourly")

        height_var = dataset["height_agl"]
        heights = np.asarray(height_var[:], dtype=float)
        if height_var.dimensions != ("height_agl",) or heights.shape != HEIGHTS_M.shape or not (
            np.allclose(heights, HEIGHTS_M, rtol=0.0, atol=1.0e-6)
        ):
            failures.append(f"unexpected height_agl values: {heights.tolist()}")
            return {"path": str(path.resolve()), "failures": failures}, decoded

        for prefix, names in (("agl", AGL_VARIABLES), ("10m", SURFACE_VARIABLES)):
            variables = [dataset[name] for name in names]
            dims = variables[0].dimensions
            expected_rank = 4 if prefix == "agl" else 3
            if (
                len(dims) != expected_rank or "time" not in dims
                or ("height_agl" in dims) != (prefix == "agl")
                or any(variable.dimensions != dims for variable in variables)
            ):
                failures.append(f"{prefix} hourly wind components have incompatible dimensions")
                continue
            spatial_dims = tuple(dim for dim in dims if dim != "time")
            spatial_shape = tuple(
                size for dim, size in zip(dims, variables[0].shape) if dim != "time"
            )
            height_axis = spatial_dims.index("height_agl") if prefix == "agl" else None
            if maximum_mach is not None:
                temperature = dataset["taix"]
                if (temperature.dimensions != tuple(dim for dim in dims if dim != "height_agl")
                        or getattr(temperature, "units", "") != "K"):
                    failures.append(f"{prefix} wind requires matching 2 m air temperature in K")
                    continue
            selection = tuple(
                slice(3, -3) if core_only and dim != "height_agl" and size > 6 else slice(None)
                for dim, size in zip(spatial_dims, spatial_shape)
            )
            for index, valid_time in enumerate(decoded):
                values = []
                complete = True
                for variable in variables:
                    value = time_slice(variable, index)
                    if not (cold_start and index == 0):
                        value = value[selection]
                    mask = np.ma.getmaskarray(value)
                    if cold_start and index == 0:
                        first_missing[variable.name] = float(np.mean(mask))
                        if not mask.all():
                            failures.append(f"cold-start {variable.name} is not entirely missing")
                        continue
                    finite = np.isfinite(np.asarray(value)) & ~mask
                    if index == len(decoded) - 1:
                        terminal_finite_fraction[variable.name] = float(np.mean(finite))
                    if not finite.all():
                        count = int(finite.size - np.count_nonzero(finite))
                        failures.append(
                            f"{valid_time.isoformat()}: {variable.name} has {count} missing or nonfinite values"
                        )
                        complete = False
                    values.append(np.asarray(value))
                if not complete or (cold_start and index == 0):
                    continue
                u, v, mean, maximum = values
                vector_speed = np.hypot(u, v)
                if maximum_mach is not None:
                    surface_selection = tuple(
                        cut for dim, cut in zip(spatial_dims, selection) if dim != "height_agl"
                    )
                    air_temperature = time_slice(temperature, index)[surface_selection]
                    kelvin = air_temperature.astype(np.float32).filled(np.nan)
                    if not np.isfinite(kelvin).all() or np.any(kelvin <= 0):
                        failures.append(f"{valid_time.isoformat()}: invalid 2 m air temperature")
                        continue
                    sound_speed = np.sqrt(DRY_AIR_GAMMA_R * kelvin)
                    if height_axis is not None:
                        sound_speed = np.expand_dims(sound_speed, height_axis)
                    observed = max(
                        float(np.max(speed / sound_speed)) for speed in (vector_speed, mean, maximum)
                    )
                    peak_mach = max(peak_mach, observed)
                    if observed > maximum_mach:
                        failures.append(
                            f"{valid_time.isoformat()}: {prefix} estimated wind Mach {observed:.4f} "
                            f"exceeds {maximum_mach:g}"
                        )
                discrepancies = (
                    ("scalar mean below vector magnitude", vector_speed - mean),
                    ("ten-minute maximum below hourly mean", mean - maximum),
                )
                warning_counts = []
                for check, difference in discrepancies:
                    warning_count = int(np.count_nonzero(difference > WIND_INVARIANT_WARNING_M_S))
                    warning_counts.append(warning_count)
                    if not warning_count:
                        continue
                    severe_count = int(np.count_nonzero(difference > WIND_INVARIANT_BLOCK_M_S))
                    detail = f"{valid_time.isoformat()}: {prefix} {check}, maximum gap {difference.max():.6g} m/s"
                    if severe_count and maximum_mach is None:
                        failures.append(f"{detail}; {severe_count} values exceed {WIND_INVARIANT_BLOCK_M_S:g} m/s")
                    else:
                        warnings.append(f"{detail}; {warning_count} values exceed {WIND_INVARIANT_WARNING_M_S:g} m/s")
                negative_values = int(np.count_nonzero(mean < 0) + np.count_nonzero(maximum < 0))
                if negative_values:
                    findings = failures if maximum_mach is None else warnings
                    findings.append(f"{valid_time.isoformat()}: {prefix} has {negative_values} negative speeds")
                if index == len(decoded) - 1:
                    invariant_counts[prefix] = {
                        "finite_count": int(mean.size),
                        "scalar_mean_below_vector_mean_count": warning_counts[0],
                        "ten_minute_max_below_hourly_mean_count": warning_counts[1],
                    }
                if height_axis is None:
                    key, peak = "wind10m_10min_max_ms", float(np.max(maximum))
                else:
                    key = "wind50m_10min_max_ms"
                    peak = float(np.max(np.take(maximum, 0, axis=height_axis)))
                maxima[key] = max(maxima[key], peak)

    return {
        "path": str(path.resolve()),
        "failures": failures,
        "warnings": warnings,
        "times": [value.isoformat() for value in decoded],
        "cold_start_missing_fraction": first_missing,
        "terminal_finite_fraction": terminal_finite_fraction,
        "invariants": invariant_counts,
        "sustained_speed_maxima_ms": maxima,
        **({"estimated_peak_mach": peak_mach} if maximum_mach is not None else {}),
    }, decoded


def compare_restart(continuous: Path, restarted: Path) -> dict:
    failures: list[str] = []
    with netCDF4.Dataset(continuous) as left, netCDF4.Dataset(restarted) as right:
        left_times = times(left)
        right_times = times(right)
        common = sorted(set(left_times) & set(right_times))
        if not common:
            return {"failures": ["continuous and restarted output have no common time"]}
        terminal = common[-1]
        left_index = left_times.index(terminal)
        right_index = right_times.index(terminal)
        matches = {}
        for name in VARIABLES:
            matches[name] = equivalent(
                time_slice(left.variables[name], left_index),
                time_slice(right.variables[name], right_index),
            )
            if not matches[name]:
                failures.append(f"restart mismatch for {name} at {terminal.isoformat()}")
    return {
        "terminal_common_time": terminal.isoformat(),
        "bitwise_equal": matches,
        "failures": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--continuous", type=Path, required=True)
    parser.add_argument("--restarted", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()

    continuous, _ = validate_file(args.continuous)
    restart = None
    failures = list(continuous["failures"])
    if args.restarted is not None:
        restarted_report, _ = validate_file(args.restarted, cold_start=False, minimum_records=1)
        failures.extend(f"restarted output: {failure}" for failure in restarted_report["failures"])
        if not restarted_report["failures"] and not continuous["failures"]:
            restart = compare_restart(args.continuous, args.restarted)
            failures.extend(restart["failures"])
    report = {
        "schema_version": 1,
        "status": "pass" if not failures else "fail",
        "failures": failures,
        "tolerances": {
            "timestamp_seconds": TIME_TOLERANCE_SECONDS,
            "wind_invariant_warning_m_s": WIND_INVARIANT_WARNING_M_S,
            "wind_invariant_block_m_s": WIND_INVARIANT_BLOCK_M_S,
        },
        "continuous": continuous,
        "restart_comparison": restart,
    }
    atomic_json_dump(args.report, report)
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
