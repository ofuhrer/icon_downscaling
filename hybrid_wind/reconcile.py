"""Reconcile a private archive against immutable daily station packages, without scheduling."""

import hashlib
import json
from pathlib import Path
import re
import sys
from .audit import audit
from .produce import START, STOP, HOUR, digest
from .publish import verify_preparation


def scoped_receipt(record, begin, meta):
    """Validate the preserved copy of the original sorted JSON and its endpoint hashes."""
    if "preparation" not in record and "preparation_sha256" not in record:
        return None
    r = record.get("preparation")
    encoded = (json.dumps(r, sort_keys=True) + "\n").encode()
    sha = hashlib.sha256(encoded).hexdigest()
    if not isinstance(r, dict) or record.get("preparation_sha256") != sha:
        raise ValueError("damaged preparation receipt")
    verify_preparation(r, begin, meta)
    return sha


def calendar(path):
    if path.with_suffix(".jsonl.ready").read_text().strip() != digest(path):
        raise ValueError("calendar digest")
    rows = [json.loads(s) for s in path.read_text().splitlines()]
    if len(rows) * 24 != (STOP - START) // HOUR or len({r["mask_sha"] for r in rows}) != 1:
        raise ValueError("wrong calendar")
    seen = {}
    for i, row in enumerate(rows):
        day = START + 24 * i * HOUR
        if (
            row["begin"] != day.isoformat(timespec="hours")
            or row["intervals"] != 24
            or row["stations"] != day.strftime("%Y-%m.npz")
            or not re.fullmatch("[0-9a-f]{64}", row["stations_sha"])
            or seen.setdefault(row["stations"], row["stations_sha"]) != row["stations_sha"]
            or not 1 <= row["min_reports"] <= row["max_reports"]
        ):
            raise ValueError("invalid daily package")
    return rows


def status(folder, plan, model, coord, hicar, *required_receipts, month=None):
    rows = calendar(plan)
    accepted = set()
    exceptions = []
    sizes = 0
    grids = set()
    receipts = set()

    def check(path, m, identity):
        nonlocal sizes
        record = json.loads(path.with_suffix(".json").read_text())
        i, h = divmod(m["first_hour"] - 1, 24)
        day = START + 24 * i * HOUR
        begin = day + h * HOUR
        n = m["hours"]
        if (
            record["coordinator"] != coord
            or record["hicar"] != hicar
            or identity[:2] != (coord, hicar)
            or record["grid_sha256"] != identity[2]
            or record["filename"] != path.name
            or record["first_utc"] != begin.isoformat()
            or record["hours"] != n
            or record["stop_utc"] != (begin + n * HOUR).isoformat()
            or record["sha256"] != path.with_suffix(".nc.ready").read_text().strip()
            or record["target_sha256"] != m["inputs"][n + 2]
            or record["domain_sha256"] != m["inputs"][0]
            or record["model_sha256"] != model
            or record["policy"] != "observed"
            or m["kind"] != "historical_mlwind"
            or m.get("forcing") != "direct"
            or m["lag_fill"] != [int(m["first_hour"] + k == 1) for k in range(n)]
        ):
            raise ValueError(f"receipt conflict {path.name}")
        sha = scoped_receipt(record, begin, m)
        if sha is not None:
            receipts.add(sha)
            print(
                path.name,
                "checked preparation",
                sha,
                "exceptions",
                len(record["preparation"]["exceptions"]),
            )
        grids.add(
            (
                record["grid_sha256"],
                record["domain_sha256"],
                record["terrain_sha256"],
                record["exposure_sha256"],
            )
        )
        sizes += path.stat().st_size
        if h or n != 24:
            exceptions.append((path.name, "partial day"))
        elif record["station_sha256"] != rows[i]["stations_sha"]:
            exceptions.append((path.name, "different station package"))
        else:
            counts = m["context_count"]
            if (min(counts), max(counts)) != (rows[i]["min_reports"], rows[i]["max_reports"]):
                raise ValueError("reporting counts")
            accepted.add(i)

    start, stop = START, STOP
    if month is not None:
        from .archive_month import days, scope

        selected = days(month)
        start, stop = selected[0], selected[-1] + 24 * HOUR
        folder = scope(folder, month)
    report = audit(folder, start, stop, visit=check)
    if set(required_receipts) - receipts:
        raise ValueError("missing required preparation receipt")
    if (
        report["overlaps"]
        or report["source_conflicts"]
        or report["versions_or_grids"] > 1
        or len(grids) > 1
    ):
        raise ValueError("mixed runs or conflicting inputs")
    indices = range((start - START) // (24 * HOUR), (stop - START) // (24 * HOUR))
    pending = [rows[i] for i in indices if i not in accepted]
    print("archive coverage", report)
    print(
        "logical netcdf bytes",
        sizes,
        "eligible daily products",
        len(accepted),
        "remaining",
        len(pending),
        "incompatible",
        len(exceptions),
        exceptions[:6],
    )
    if exceptions:
        print("Use a fresh destination for replacements. Never add overlapping blocks.")
    return pending


if __name__ == "__main__":
    status(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:])
