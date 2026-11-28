#!/usr/bin/env python3
"""Add native REA-L ending-hour global shortwave to a station-reference CSV."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
import math
import os
from pathlib import Path
import sys

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from preprocessing.hicarprep.icon_atmosphere import (  # noqa: E402
    field_grid_uuid,
    grib_time,
    metadata,
    normalized_uuid,
    running_average_end_step,
)


RADIATION_FIELDS = ("ASWDIR_S", "ASWDIFD_S")
OUTPUT_COLUMN = "global_shortwave_ref_w_m2"


def parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def read_reference(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"valid_time", "station_key", "source_cell"}
        if reader.fieldnames is None or not required <= set(reader.fieldnames):
            raise ValueError(f"{path}: missing required native-reference columns")
        if OUTPUT_COLUMN in reader.fieldnames:
            raise ValueError(f"{path}: already contains {OUTPUT_COLUMN}")
        rows = list(reader)
        fieldnames = list(reader.fieldnames)
    if not rows:
        raise ValueError(f"{path}: no reference rows")
    return fieldnames, rows


def sample_running_means(
    radiation_paths: list[Path], source_cells: np.ndarray, source_uuid: str | None = None
) -> dict[tuple[datetime, int, str], np.ndarray]:
    import earthkit.data as ekd

    sampled: dict[tuple[datetime, int, str], np.ndarray] = {}
    if source_cells.size == 0 or np.any(source_cells < 0):
        raise ValueError("source_cell indices must be nonempty and nonnegative")
    for path in radiation_paths:
        for field in ekd.from_source("file", str(path)).to_fieldlist():
            name = str(metadata(field, "shortName") or "").upper()
            if name not in RADIATION_FIELDS:
                continue
            step = running_average_end_step(field)
            uuid = field_grid_uuid(field)
            if not uuid or (source_uuid is not None and uuid != source_uuid):
                raise ValueError(f"{path}: radiation field {name} has an incompatible grid UUID")
            source_uuid = uuid
            if step < 0 or step > 24:
                raise ValueError(f"{path}: unsupported {name} endStep={step}")
            key = (parse_time(grib_time(field, "dataDate", "dataTime")), step, name)
            if key in sampled:
                raise ValueError(f"duplicate REA-L shortwave field {key}")
            values = np.ma.asarray(field.to_numpy(flatten=True), dtype=np.float64).filled(np.nan)
            if int(np.max(source_cells)) >= values.size:
                raise ValueError(f"{path}: source_cell exceeds radiation field size")
            sampled[key] = values[source_cells]
    return sampled


def derive_shortwave(
    sampled: dict[tuple[datetime, int, str], np.ndarray],
    cycle_starts: list[datetime],
) -> dict[datetime, np.ndarray]:
    result: dict[datetime, np.ndarray] = {}
    for start in cycle_starts:
        for name in RADIATION_FIELDS:
            missing = [
                step for step in range(25) if (start, step, name) not in sampled
            ]
            if missing:
                raise ValueError(
                    f"{start.isoformat()} {name}: missing end steps {missing}"
                )
        for hour in range(1, 25):
            ending = np.zeros_like(sampled[(start, 0, RADIATION_FIELDS[0])])
            for name in RADIATION_FIELDS:
                ending += hour * sampled[(start, hour, name)]
                ending -= (hour - 1) * sampled[(start, hour - 1, name)]
            minimum = float(np.nanmin(ending))
            if minimum < -1.0:
                raise ValueError(
                    f"{start.isoformat()} hour {hour}: derived shortwave minimum "
                    f"is {minimum:g} W m-2"
                )
            result[start + timedelta(hours=hour)] = np.maximum(ending, 0.0)
    return result


def enrich(
    input_path: Path, radiation_paths: list[Path]
) -> tuple[list[str], list[dict[str, str]]]:
    fieldnames, rows = read_reference(input_path)
    unique_cells = np.asarray(
        sorted({int(row["source_cell"]) for row in rows}), dtype=np.int64
    )
    cell_position = {int(cell): index for index, cell in enumerate(unique_cells)}
    times = sorted({parse_time(row["valid_time"]) for row in rows})
    if times != [times[0] + timedelta(hours=hour) for hour in range(len(times))]:
        raise ValueError("native-reference timestamps are not consecutive hours")
    cycle_starts = [
        times[0] + timedelta(days=day)
        for day in range((times[-1] - times[0]).days)
    ]
    if times[-1] != times[0] + timedelta(days=len(cycle_starts)):
        raise ValueError("native-reference interval must span whole days")
    source_uuid = None
    if "source_grid_uuid" in fieldnames:
        grid_ids = {normalized_uuid(row["source_grid_uuid"]) for row in rows}
        if len(grid_ids) != 1 or "" in grid_ids:
            raise ValueError("station reference requires one consistent source grid UUID")
        source_uuid = grid_ids.pop()
    sampled = sample_running_means(radiation_paths, unique_cells, source_uuid)
    shortwave = derive_shortwave(sampled, cycle_starts)
    expected_keys = set(sampled)
    required_keys = {
        (start, step, name)
        for start in cycle_starts
        for step in range(25)
        for name in RADIATION_FIELDS
    }
    if expected_keys != required_keys:
        extra = sorted(expected_keys - required_keys)
        raise ValueError(f"radiation inputs contain unexpected fields: {extra}")

    for row in rows:
        valid = parse_time(row["valid_time"])
        if valid == times[0]:
            value = 0.0
        else:
            values = shortwave.get(valid)
            if values is None:
                raise ValueError(f"missing ending-hour shortwave for {valid.isoformat()}")
            value = float(values[cell_position[int(row["source_cell"])]])
        if not math.isfinite(value):
            raise ValueError(f"nonfinite shortwave for {valid}/{row['station_key']}")
        row[OUTPUT_COLUMN] = f"{value:.12g}"
    return fieldnames + [OUTPUT_COLUMN], rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--radiation-grib", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or Path(f"{args.output}.ready").exists():
        raise SystemExit(f"refusing to overwrite existing output/marker: {args.output}")
    fieldnames, rows = enrich(args.input, args.radiation_grib)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    partial = args.output.with_name(f".{args.output.name}.partial.{os.getpid()}")
    try:
        with partial.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(partial, args.output)
        Path(f"{args.output}.ready").touch()
    finally:
        partial.unlink(missing_ok=True)
    print(f"PASS rows={len(rows)} output={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
