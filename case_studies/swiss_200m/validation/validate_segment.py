#!/usr/bin/env python3
"""Verify that one HICAR segment is complete and uses the selected R&D physics."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta
import json
import math
import sys
from pathlib import Path

import netCDF4
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from case_studies.swiss_200m.validation.validate_wind_climatology_output import (  # noqa: E402
    VARIABLES,
    WIND_INVARIANT_BLOCK_M_S,
    WIND_INVARIANT_WARNING_M_S,
    validate_file,
)


class SegmentValidationError(SystemExit):
    """A completed model run produced an invalid segment."""


REQUIRED_PHYSICS = {
    "physics.wind": "variational solver",
    "physics.mp": "morrison",
    "physics.pbl": "ysu",
    "physics.lsm": "noahmp",
    "lsm.nmp_opt_sfc": "1",
    "sfc.iz0tlnd": "1",
    "pbl.ysu_topdown_pblmix": "0",
    "rad.icloud": "3",
    "rad.cldovrlp": "2",
    "rad.read_ghg": "F",
    "rad.terrain_shading": "T",
    "rad.terrain_direct_sw": "T",
    "rad.terrain_diffuse_sw": "T",
    "rad.terrain_reflected_sw": "F",
    "rad.terrain_longwave": "F",
    "wind.wind_solver_iterations": "2500",
    "adv.advect_density": "T",
    "domain.nz": "80",
}


def expected_physics(radiation_scheme: str) -> dict[str, str]:
    return {
        **REQUIRED_PHYSICS,
        "physics.rad": radiation_scheme.upper(),
    }


def decode_times(path: Path) -> list[datetime]:
    with netCDF4.Dataset(path) as dataset:
        if "time" not in dataset.variables or dataset["time"].size == 0:
            raise SegmentValidationError(f"{path}: missing time coordinate")
        variable = dataset["time"]
        values = netCDF4.num2date(
            variable[:], variable.units,
            calendar=getattr(variable, "calendar", "standard"),
        )
        return [
            datetime(value.year, value.month, value.day, value.hour, value.minute, value.second)
            for value in values
        ]


def core_values(variable: netCDF4.Variable) -> np.ndarray:
    values = np.ma.asarray(variable[:]).filled(np.nan).astype(np.float64, copy=False)
    if values.ndim >= 2 and values.shape[-1] > 6 and values.shape[-2] > 6:
        values = values[(slice(None),) * (values.ndim - 2) + (slice(3, -3), slice(3, -3))]
    return values


def require_finite_outputs(paths: list[Path], *, hourly_wind: bool = False) -> None:
    failures: list[str] = []
    for path in paths:
        with netCDF4.Dataset(path) as dataset:
            for name, variable in dataset.variables.items():
                if hourly_wind and name in VARIABLES:
                    continue
                if "time" not in variable.dimensions or variable.dtype.kind != "f":
                    continue
                values = core_values(variable)
                count = int(values.size - np.isfinite(values).sum())
                if count:
                    failures.append(f"{path.name}:{name}={count}")
    if failures:
        raise SegmentValidationError("non-finite model output in domain core: " + ", ".join(failures[:20]))


def require_bounded_output_winds(
    paths: list[Path], maximum_speed_ms: float
) -> dict[str, float]:
    """Require bounded 10 m and 50 m winds across every closed output file."""
    maxima = {"wind10m_max_ms": 0.0, "wind50m_max_ms": 0.0}
    for path in paths:
        with netCDF4.Dataset(path) as dataset:
            required = {"height_agl", "u10m", "v10m", "u_agl", "v_agl"}
            missing = sorted(required.difference(dataset.variables))
            if missing:
                raise SegmentValidationError(f"{path}: missing bounded-wind variables {missing}")
            height_matches = np.flatnonzero(
                np.isclose(np.asarray(dataset["height_agl"][:]), 50.0)
            )
            if height_matches.size != 1:
                raise SegmentValidationError(f"{path}: expected exactly one 50 m AGL output level")
            height_index = int(height_matches[0])
            specifications = (
                ("wind10m_max_ms", "u10m", "v10m", None),
                ("wind50m_max_ms", "u_agl", "v_agl", height_index),
            )
            for key, u_name, v_name, level in specifications:
                if dataset[u_name].shape[0] != dataset[v_name].shape[0]:
                    raise SegmentValidationError(f"{path}: {u_name}/{v_name} time dimensions differ")
                for index in range(dataset[u_name].shape[0]):
                    if level is None:
                        u_values = core_values(dataset[u_name][index])
                        v_values = core_values(dataset[v_name][index])
                    else:
                        u_values = core_values(dataset[u_name][index, level])
                        v_values = core_values(dataset[v_name][index, level])
                    maxima[key] = max(
                        maxima[key], float(np.max(np.hypot(u_values, v_values)))
                    )
    failures = {
        name: value for name, value in maxima.items() if value > maximum_speed_ms
    }
    if failures:
        raise SegmentValidationError(
            f"output wind speed exceeds {maximum_speed_ms:g} m s-1: "
            + json.dumps(failures, sort_keys=True)
        )
    return {"limit_ms": maximum_speed_ms, **maxima}


def require_hourly_wind_outputs(
    file_times: dict[Path, list[datetime]],
    *,
    cold_start: datetime | None,
    maximum_speed_ms: float | None,
    maximum_speed_10m_ms: float | None = None,
    maximum_mach: float | None = None,
) -> dict:
    maxima = {"wind10m_10min_max_ms": 0.0, "wind50m_10min_max_ms": 0.0}
    warnings = []
    peak_mach = 0.0
    for path, times in file_times.items():
        report, _ = validate_file(
            path, cold_start=times[0] == cold_start, minimum_records=1, core_only=True,
            maximum_mach=maximum_mach,
        )
        if report["failures"]:
            raise SegmentValidationError(f"{path}: " + "; ".join(report["failures"][:20]))
        warnings.extend(report["warnings"])
        peak_mach = max(peak_mach, report.get("estimated_peak_mach", 0.0))
        for key, value in report["sustained_speed_maxima_ms"].items():
            maxima[key] = max(maxima[key], value)
    bounds = {"limit_ms": maximum_speed_ms}
    if maximum_mach is not None:
        bounds.update(
            limit_ms=None, mach_limit=maximum_mach, estimated_peak_mach=peak_mach,
            sound_speed_temperature="hourly endpoint 2 m air temperature (taix)",
            advisory_ms=maximum_speed_ms,
        )
        if maximum_speed_ms is not None and max(maxima.values()) > maximum_speed_ms:
            warnings.append(
                f"ten-minute sustained wind exceeds the {maximum_speed_ms:g} m/s advisory threshold: {maxima}"
            )
    elif maximum_speed_10m_ms is not None:
        bounds["wind10m_limit_ms"] = maximum_speed_10m_ms
        speed_10m = maxima["wind10m_10min_max_ms"]
        speed_50m = maxima["wind50m_10min_max_ms"]
        if speed_10m > maximum_speed_10m_ms or speed_50m > maximum_speed_ms:
            raise SegmentValidationError(
                f"ten-minute sustained wind exceeds its ceiling "
                f"({maximum_speed_10m_ms:g} m/s at 10 m, {maximum_speed_ms:g} m/s at 50 m): {maxima}"
            )
        if speed_10m > maximum_speed_ms:
            warnings.append(
                f"ten-minute sustained wind at 10 m reached {speed_10m:.2f} m/s, "
                f"above the {maximum_speed_ms:g} m/s advisory threshold"
            )
    elif maximum_speed_ms is not None and max(maxima.values()) > maximum_speed_ms:
        raise SegmentValidationError(f"ten-minute sustained wind exceeds {maximum_speed_ms:g} m s-1: {maxima}")
    return {**bounds, **maxima, "warnings": warnings}


def require_restart_state(dataset: netCDF4.Dataset) -> None:
    bounds = {
        "potential_temperature": (150.0, 500.0),
        "temperature": (150.0, 350.0),
        "pressure": (5_000.0, 120_000.0),
        "density": (0.05, 2.0),
        "qv": (0.0, 0.1),
        "u": (-200.0, 200.0),
        "v": (-200.0, 200.0),
        "w": (-200.0, 200.0),
    }
    failures: dict[str, str] = {}
    for name, (lower, upper) in bounds.items():
        if name not in dataset.variables:
            failures[name] = "missing"
            continue
        values = core_values(dataset[name])
        finite = np.isfinite(values)
        if not finite.all():
            failures[name] = f"{int(values.size - finite.sum())} non-finite values"
        elif values.min() < lower or values.max() > upper:
            failures[name] = f"range [{values.min():.6g}, {values.max():.6g}]"
    if failures:
        raise SegmentValidationError("invalid terminal restart state: " + json.dumps(failures, sort_keys=True))


def numeric_attribute_mismatches(
    dataset: netCDF4.Dataset,
    expected: dict[str, float],
    *,
    tolerance: float = 1.0e-8,
) -> dict[str, dict[str, str | float]]:
    """Return missing, non-numeric, non-finite, or unequal numeric attributes."""
    mismatches: dict[str, dict[str, str | float]] = {}
    for name, expected_value in expected.items():
        if name not in dataset.ncattrs():
            mismatches[name] = {"actual": "missing", "expected": expected_value}
            continue
        raw_value = getattr(dataset, name)
        try:
            actual_value = float(raw_value)
        except (TypeError, ValueError):
            mismatches[name] = {"actual": str(raw_value), "expected": expected_value}
            continue
        if not math.isfinite(actual_value) or not math.isclose(
            actual_value, expected_value, rel_tol=0.0, abs_tol=tolerance
        ):
            mismatches[name] = {"actual": str(raw_value), "expected": expected_value}
    return mismatches


def allow_legacy_missing_domain_height(
    mismatches: dict[str, dict[str, str | float]], *, allowed: bool
) -> bool:
    """Remove only the known missing legacy height attribute when explicitly allowed."""
    expected_missing = {"actual": "missing", "expected": 20.0}
    if allowed and mismatches.get("domain.height_lowest_level") == expected_missing:
        mismatches.pop("domain.height_lowest_level")
        return True
    return False


WIND_ITERATION_ATTR = "wind.wind_iterations"
# options_t%generate_config_string excludes these session fields from restart checks.
RESTART_SESSION_ATTRS = {
    "forcing.sparse_lbc_first", "forcing.sparse_lbc_count",
    "general.debug", "general.interactive", "general.comment",
    "lt.read_LUT", "lt.write_LUT", "lt.u_LUT_Filename", "lt.v_LUT_Filename",
    "lt.overwrite_lt_lut",
}


def require_wind_iterations(restart: netCDF4.Dataset, expected: int) -> None:
    actual = getattr(restart, WIND_ITERATION_ATTR, None)
    if str(actual) != str(expected):
        raise SegmentValidationError(f"restart {WIND_ITERATION_ATTR} is {actual!r}, expected {expected}")


def require_wind_iteration_transition(
    previous: netCDF4.Dataset, current: netCDF4.Dataset, previous_iterations: int,
) -> None:
    require_wind_iterations(previous, previous_iterations)
    keys = set(previous.ncattrs()) | set(current.ncattrs())
    changed = sorted(
        key for key in keys - RESTART_SESSION_ATTRS - {WIND_ITERATION_ATTR}
        if "." in key and not key.startswith(("output.", "restart."))
        and getattr(previous, key, None) != getattr(current, key, None)
    )
    if changed:
        raise SegmentValidationError(
            "unexpected restart configuration changes: " + ", ".join(changed)
        )


def expected_output_times(
    start: datetime, end: datetime, interval_seconds: int, *, continued: bool
) -> list[datetime]:
    """Return times written by a cold-start or restart segment.

    HICAR writes the initial time for a cold start.  On restart that timestamp
    already belongs to the preceding segment and only subsequent times are
    written in the new output directory.
    """
    value = start + (timedelta(seconds=interval_seconds) if continued else timedelta())
    result = []
    while value <= end:
        result.append(value)
        value += timedelta(seconds=interval_seconds)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--restart", type=Path, required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument(
        "--restart-time",
        help="checkpoint timestamp; defaults to --end for a final segment",
    )
    parser.add_argument("--output-interval", type=int, required=True)
    parser.add_argument("--output-profile", default="evaluation",
                        choices=("station", "evaluation", "wind_climatology", "lidar", "debug"))
    parser.add_argument("--max-sustained-wind-speed-ms", type=float,
                        help="bound the maximum ten-minute mean at 10 m and 50 m")
    parser.add_argument("--max-sustained-wind-speed-10m-ms", type=float,
                        help="raise the 10 m ceiling and retain the shared ceiling as a warning at 10 m")
    parser.add_argument("--max-hourly-wind-mach", type=float,
                        help="use estimated Mach as the hard wind ceiling and fixed speeds as advisories")
    parser.add_argument("--radiation-update-interval", type=float, default=600.0)
    parser.add_argument(
        "--radiation-scheme", choices=("rrtmgp", "rrtmg"), default="rrtmgp"
    )
    parser.add_argument("--alpha-const", type=float, default=1.0)
    parser.add_argument(
        "--max-wind-speed-ms",
        type=float,
        help="optional fail-closed physical-core bound for 10 m and 50 m wind",
    )
    parser.add_argument("--forcing-list", type=Path, required=True)
    parser.add_argument(
        "--boundary-list",
        type=Path,
        help="optional sparse-LBC list when sparse relaxation is selected",
    )
    parser.add_argument(
        "--allow-input-superset",
        action="store_true",
        help="accept one ordered campaign-wide list that brackets this segment",
    )
    parser.add_argument("--continued", action="store_true")
    parser.add_argument("--wind-iterations", type=int)
    parser.add_argument("--previous-restart", type=Path)
    parser.add_argument("--previous-wind-iterations", type=int)
    parser.add_argument(
        "--allow-missing-domain-height-provenance",
        action="store_true",
        help=(
            "accept only a missing domain.height_lowest_level attribute from a "
            "legacy executable; wrong or non-finite values still fail"
        ),
    )
    args = parser.parse_args()
    if args.previous_restart is not None or args.previous_wind_iterations is not None:
        if (
            args.previous_restart is None or args.previous_wind_iterations is None
            or args.wind_iterations is None or args.previous_wind_iterations == args.wind_iterations
        ):
            parser.error("a wind iteration transition requires the prior restart and both iteration counts")

    start = datetime.fromisoformat(args.start.replace("T", " ").replace("Z", ""))
    end = datetime.fromisoformat(args.end.replace("T", " ").replace("Z", ""))
    restart_time = datetime.fromisoformat(
        (args.restart_time or args.end).replace("T", " ").replace("Z", "")
    )
    if (
        end <= start
        or args.output_interval <= 0
        or args.radiation_update_interval <= 0.0
    ):
        raise SystemExit("invalid segment interval")
    hourly_wind = args.output_profile == "wind_climatology"
    for limit in (args.max_wind_speed_ms, args.max_sustained_wind_speed_ms):
        if limit is not None and (not math.isfinite(limit) or limit <= 0):
            raise SystemExit("invalid wind speed limit")
    if hourly_wind and (args.output_interval != 3600 or args.max_wind_speed_ms is not None):
        raise SystemExit("wind_climatology requires hourly output and the sustained wind ceiling")
    if args.max_sustained_wind_speed_10m_ms is not None and (
        args.max_sustained_wind_speed_ms is None
        or not math.isfinite(args.max_sustained_wind_speed_10m_ms)
        or args.max_sustained_wind_speed_10m_ms <= args.max_sustained_wind_speed_ms
    ):
        raise SystemExit("the 10 m wind ceiling must be finite and above the shared ceiling")
    if not hourly_wind and args.max_sustained_wind_speed_ms is not None:
        raise SystemExit("the sustained wind ceiling requires wind_climatology output")
    if args.max_hourly_wind_mach is not None and (
        not hourly_wind or not 0 < args.max_hourly_wind_mach <= 1
    ):
        raise SystemExit("the Mach limit requires wind_climatology and a fraction in (0, 1]")
    if not start < restart_time <= end:
        raise SystemExit("restart time must be inside the integrated segment")

    output_files = sorted(args.output_dir.glob("*.nc"))
    if not output_files:
        raise SegmentValidationError("segment has no NetCDF output")
    file_times = {path: decode_times(path) for path in output_files}
    output_times = sorted(value for values in file_times.values() for value in values)
    expected = expected_output_times(
        start, end, args.output_interval, continued=args.continued
    )
    if output_times != expected:
        raise SegmentValidationError(
            f"output times {output_times[0]}..{output_times[-1]} ({len(output_times)}) "
            f"do not equal expected {expected[0]}..{expected[-1]} ({len(expected)})"
        )
    require_finite_outputs(output_files, hourly_wind=hourly_wind)
    wind_speed_bounds = None
    sustained_wind_speed_bounds = None
    if hourly_wind:
        sustained_wind_speed_bounds = require_hourly_wind_outputs(
            file_times,
            cold_start=None if args.continued else start,
            maximum_speed_ms=args.max_sustained_wind_speed_ms,
            maximum_speed_10m_ms=args.max_sustained_wind_speed_10m_ms,
            maximum_mach=args.max_hourly_wind_mach,
        )
    elif args.max_wind_speed_ms is not None:
        wind_speed_bounds = require_bounded_output_winds(output_files, args.max_wind_speed_ms)

    if not args.restart.is_file() or args.restart.stat().st_size == 0:
        raise SegmentValidationError(f"missing or empty terminal restart: {args.restart}")
    restart_times = decode_times(args.restart)
    if restart_times != [restart_time]:
        raise SegmentValidationError(f"checkpoint time is {restart_times}, expected {[restart_time]}")
    with netCDF4.Dataset(args.restart) as restart:
        required_physics = expected_physics(args.radiation_scheme)
        require_restart_state(restart)
        if args.wind_iterations is not None:
            require_wind_iterations(restart, args.wind_iterations)
        if args.previous_restart is not None:
            with netCDF4.Dataset(args.previous_restart) as previous:
                require_wind_iteration_transition(previous, restart, args.previous_wind_iterations)
        mismatches = {
            name: {"actual": str(getattr(restart, name, "")), "expected": expected_value}
            for name, expected_value in required_physics.items()
            if str(getattr(restart, name, "")) != expected_value
        }
    if mismatches:
        raise SegmentValidationError("restart physics mismatch: " + json.dumps(mismatches, sort_keys=True))
    with netCDF4.Dataset(args.restart) as restart:
        numeric_physics = {
            "wind.alpha_const": args.alpha_const,
            "rad.update_interval_rad": args.radiation_update_interval,
            "rad.tzone": 0.0,
            "rad.terrain_refl_radius": 1500.0,
            "domain.height_lowest_level": 20.0,
        }
        numeric_mismatches = numeric_attribute_mismatches(restart, numeric_physics)
    missing_domain_height_provenance = allow_legacy_missing_domain_height(
        numeric_mismatches,
        allowed=args.allow_missing_domain_height_provenance,
    )
    if numeric_mismatches:
        raise SegmentValidationError(
            "restart numeric physics mismatch: " + json.dumps(numeric_mismatches, sort_keys=True)
        )

    forcing = [line.strip().strip('"') for line in args.forcing_list.read_text().splitlines() if line.strip()]
    boundaries = (
        [
            line.strip().strip('"')
            for line in args.boundary_list.read_text().splitlines()
            if line.strip()
        ]
        if args.boundary_list is not None
        else None
    )
    expected_inputs = math.ceil((end - start).total_seconds() / 3600) + 1
    if boundaries is not None and len(forcing) != len(boundaries):
        raise SegmentValidationError("forcing and LBC lists have different record counts")
    if args.allow_input_superset:
        valid_count = len(forcing) >= expected_inputs
    else:
        valid_count = len(forcing) == expected_inputs
    if not valid_count:
        raise SegmentValidationError("forcing/LBC lists do not contain every integrated hourly endpoint")

    warnings = sustained_wind_speed_bounds.pop("warnings") if hourly_wind else []
    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)
    print(json.dumps({
        "start": args.start,
        "end": args.end,
        "restart_time": restart_time.isoformat(),
        "output_files": len(output_files),
        "output_times": len(output_times),
        "restart": str(args.restart),
        "forcing_records": len(forcing),
        "boundary_records": len(boundaries) if boundaries is not None else 0,
        "boundary_relaxation": "sparse_lbc" if boundaries is not None else "regular_forcing",
        "radiation_scheme": args.radiation_scheme,
        "wind_iterations": args.wind_iterations,
        "previous_wind_iterations": args.previous_wind_iterations,
        "input_list_policy": "bracketing_superset" if args.allow_input_superset else "exact_segment",
        "missing_domain_height_provenance": missing_domain_height_provenance,
        "output_profile": args.output_profile,
        "wind_invariant_warning_ms": WIND_INVARIANT_WARNING_M_S if hourly_wind else None,
        "wind_invariant_block_ms": (
            WIND_INVARIANT_BLOCK_M_S if hourly_wind and args.max_hourly_wind_mach is None else None
        ),
        "validation_warnings": warnings,
        "wind_speed_bounds": wind_speed_bounds,
        "sustained_wind_speed_bounds": sustained_wind_speed_bounds,
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SegmentValidationError as error:
        print(error, file=sys.stderr)
        raise SystemExit(42) from None
