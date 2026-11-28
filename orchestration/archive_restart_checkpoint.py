#!/usr/bin/env python3
"""Deflate a closed HICAR checkpoint and verify the full state before publishing."""

from __future__ import annotations

import argparse
from itertools import product
import fcntl
import json
import math
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

import netCDF4
import numpy as np

from .monthly_checkpoints import checkpoint_archive_receipt
from .segment_reports import completed_report
from .wind_archive_receipts import file_sha256


def attributes_equal(left, right, ignore=()):
    names = set(left.ncattrs()) - set(ignore)
    if names != set(right.ncattrs()) - set(ignore):
        return False
    for name in names:
        a, b = np.asarray(left.getncattr(name)), np.asarray(right.getncattr(name))
        if a.dtype != b.dtype or not np.array_equal(a, b, equal_nan=a.dtype.kind in "fc"):
            return False
    return True


def blocks(variable):
    shape = variable.shape
    if not shape:
        yield Ellipsis
        return
    if 0 in shape:
        return
    layout = variable.chunking()
    chunks = list(shape if layout == "contiguous" else layout)
    while math.prod(chunks) * variable.dtype.itemsize > 64 * 1024**2:
        axis = next(index for index, size in enumerate(chunks) if size > 1)
        chunks[axis] = (chunks[axis] + 1) // 2
    for start in product(*(range(0, size, chunk) for size, chunk in zip(shape, chunks))):
        yield tuple(slice(pos, min(pos + chunk, size))
                    for pos, chunk, size in zip(start, chunks, shape))


def compare_netcdf(left_path: Path, right_path: Path, *, ignore_global=()) -> int:
    """Compare metadata and raw variable bytes using bounded NetCDF hyperslabs."""
    with netCDF4.Dataset(left_path) as left, netCDF4.Dataset(right_path) as right:
        left.set_auto_maskandscale(False)
        right.set_auto_maskandscale(False)
        left_dimensions = {name: (len(dim), dim.isunlimited()) for name, dim in left.dimensions.items()}
        right_dimensions = {name: (len(dim), dim.isunlimited()) for name, dim in right.dimensions.items()}
        if left_dimensions != right_dimensions or set(left.variables) != set(right.variables):
            raise ValueError("NetCDF dimension or variable inventory differs")
        if not attributes_equal(left, right, ignore=ignore_global):
            raise ValueError("NetCDF global attributes differ")
        for name, original in left.variables.items():
            copied = right[name]
            if (original.dimensions != copied.dimensions or original.dtype != copied.dtype
                    or not attributes_equal(original, copied)):
                raise ValueError(f"{name}: NetCDF variable schema differs")
            for block in blocks(copied):
                before, after = np.asarray(original[block]), np.asarray(copied[block])
                if before.tobytes() != after.tobytes():
                    raise ValueError(f"{name}{block}: NetCDF values differ")
        return len(left.variables)


def publish_checkpoint(attempt: Path, destination: Path, deflate: int) -> dict:
    report_path = attempt / "segment.json"
    report = completed_report(attempt)
    if report is None:
        raise ValueError("checkpoint source is not a completed segment")
    source = Path(report["restart"])
    if source.parent.resolve() != (attempt / "restart").resolve():
        raise ValueError("checkpoint path does not belong to the completed attempt")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.with_name(f".{destination.name}.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ready = destination / "checkpoint.ready"
        if destination.exists():
            receipt = checkpoint_archive_receipt(destination, report_path, require_ready=False)
            if receipt["deflate"] != deflate:
                raise ValueError("existing checkpoint archive uses a different deflate level")
            if not ready.is_file():
                if file_sha256(destination / receipt["filename"]) != receipt["archive_sha256"]:
                    raise ValueError("cannot recover the checkpoint archive publication marker")
                ready.touch()
            return receipt
        if source.is_symlink() or not source.is_file() or not source.stat().st_size:
            raise ValueError(f"missing regular checkpoint file: {source}")
        nccopy = shutil.which("nccopy")
        if not nccopy:
            raise RuntimeError("nccopy is required to archive checkpoints")
        before = source.stat()
        report_sha = file_sha256(report_path)
        with TemporaryDirectory(dir=destination.parent, prefix=f".{destination.name}.partial-") as work:
            stage = Path(work)
            compressed = stage / source.name
            started = perf_counter()
            subprocess.run([nccopy, "-k", "netCDF-4", "-s", "-d", str(deflate),
                            str(source), str(compressed)], check=True)
            compression_seconds = perf_counter() - started
            started = perf_counter()
            variables = compare_netcdf(source, compressed)
            source_sha = file_sha256(source)
            compressed_sha = file_sha256(compressed)
            after = source.stat()
            if (before.st_size, before.st_mtime_ns, before.st_ino) != (
                after.st_size, after.st_mtime_ns, after.st_ino
            ) or file_sha256(report_path) != report_sha:
                raise ValueError("source checkpoint or segment report changed during archival")
            receipt = {
                "schema_version": 1, "status": "validated", "filename": compressed.name,
                "restart_time": report["end"], "segment_report_sha256": report_sha,
                "source_bytes": before.st_size, "source_sha256": source_sha,
                "archive_bytes": compressed.stat().st_size, "archive_sha256": compressed_sha,
                "deflate": deflate, "shuffle": True, "verified_variables": variables,
                "compression_seconds": compression_seconds,
                "verification_seconds": perf_counter() - started,
            }
            (stage / "checkpoint.json").write_text(json.dumps(receipt, indent=2) + "\n")
            stage.rename(destination)
        ready.touch()
        return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attempt", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--deflate", type=int, choices=range(1, 10), default=1)
    args = parser.parse_args()
    print(json.dumps(publish_checkpoint(args.attempt, args.destination, args.deflate), indent=2))


if __name__ == "__main__":
    main()
