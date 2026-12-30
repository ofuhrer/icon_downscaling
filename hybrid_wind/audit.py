"""Audit a closed archive and produce the exact missing UTC intervals."""

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import numpy as np
import netCDF4 as nc

from .produce import START, STOP, HOUR, FIELDS, digest


def spans(mask, start):
    """Return contiguous runs as UTC half-open intervals."""
    edges = np.flatnonzero(np.diff(np.r_[0, mask.astype(int), 0]))
    return [
        [(start + int(a) * HOUR).isoformat(), (start + int(b) * HOUR).isoformat()]
        for a, b in edges.reshape(-1, 2)
    ]


def grid_id(f):
    h = hashlib.sha256()
    for k in ("x", "y", "lat", "lon"):
        x = f[k][:]
        if np.ma.is_masked(x) or not np.isfinite(x).all():
            raise ValueError("invalid grid")
        h.update(x.astype("<f8").tobytes())
    return h.hexdigest()


def inspect(path):
    if path.with_suffix(".nc.ready").read_text().strip() != digest(path):
        raise ValueError(f"checksum mismatch {path}")
    with nc.Dataset(path) as f:
        meta = json.loads(f.signature)
        first, n = meta["first_hour"], meta["hours"]
        hours = np.arange(first, first + n)
        if not 1 <= n <= 24 or f.conditioning != meta["kind"]:
            raise ValueError(f"bad block {path}")
        if (
            f["time"].units != "hours since 2005-01-01 00:00:00 UTC"
            or f["time"].calendar != "proleptic_gregorian"
        ):
            raise ValueError("wrong time convention")
        np.testing.assert_array_equal(f["time"][:], hours)
        np.testing.assert_array_equal(f["time_bounds"][:], np.column_stack((hours - 1, hours)))
        for k in ("lag_fill", "context_count"):
            np.testing.assert_array_equal(f[k][:], meta[k])
        if f["height"].getValue() != 10 or not np.all(
            (f["max_flux_error"][:] >= 0) & (f["max_flux_error"][:] <= 1e-8)
        ):
            raise ValueError(f"invalid closure or height {path}")
        for k, std in FIELDS.items():
            v = f[k]
            if (
                v.shape != (n, len(f["y"]), len(f["x"]))
                or v.standard_name != std
                or v.units != "m s-1"
                or v.cell_methods != "time: mean"
            ):
                raise ValueError(f"invalid quantity {path} {k}")
        return meta, (meta["coordinator"], meta["hicar"], grid_id(f), f.method)


def audit(folder, start=START, stop=STOP, *, visit=None):
    if not START <= start < stop <= STOP or any((t - START) % HOUR for t in [start, stop]):
        raise ValueError("invalid audit interval")
    n = (stop - start) // HOUR
    offset = (start - START) // HOUR
    count = np.zeros(n, dtype=int)
    diagnostic = np.zeros(n, bool)
    filled = np.zeros(n, bool)
    kinds = {}
    revisions = set()
    edges = {}
    conflicts = []
    for marker in sorted(folder.rglob("*.nc.ready")):
        path = marker.with_suffix("")
        meta, identity = inspect(path)
        first = meta["first_hour"] - 1 - offset
        end = first + meta["hours"]
        if not 0 <= first < end <= n:
            raise ValueError(f"block outside audit window {path}")
        if visit is not None:
            visit(path, meta, identity)
        revisions.add(identity)
        kind = meta["kind"]
        kinds[kind] = kinds.get(kind, 0) + meta["hours"]
        count[first:end] += 1
        diagnostic[first:end] |= kind == "diagnostic_only"
        filled[first:end] |= np.asarray(meta["lag_fill"]) != 0
        # A reused timestamp must have the same source unless the dated
        # static changes. Surface/geometry checksums may differ across days.
        grid = meta["inputs"][0]
        for j, sha in enumerate(meta["inputs"][1 : meta["hours"] + 2], first):
            if edges.setdefault((j, grid), sha) != sha:
                conflicts.append((start + j * HOUR).isoformat())
    missing = spans(count == 0, start)
    overlaps = spans(count > 1, start)
    return dict(
        hours=n,
        covered=int((count > 0).sum()),
        counts=kinds,
        missing=missing,
        overlaps=overlaps,
        diagnostic=spans(diagnostic, start),
        lag_filled=spans(filled, start),
        source_conflicts=conflicts,
        versions_or_grids=len(revisions),
        complete=bool(
            len(revisions) == 1
            and not conflicts
            and not missing
            and not overlaps
            and not diagnostic.any()
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--start", type=datetime.fromisoformat, default=START)
    parser.add_argument("--stop", type=datetime.fromisoformat, default=STOP)
    args = parser.parse_args()
    report = audit(**vars(args))
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["complete"] else 1)
