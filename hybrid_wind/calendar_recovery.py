"""Recover a private copy of a pinned station calendar without changing the source."""

from pathlib import Path
import os
import shutil
import sys
import numpy as np

from .calendar_plan import months, monthly
from .history import station_data
from .point_year import CALENDAR
from .produce import digest
from .reconcile import calendar


def scan(source):
    plan = source / "days.jsonl"
    if digest(plan) != CALENDAR:
        raise ValueError("unexpected station calendar")
    rows = calendar(plan)
    failures = {}
    for name, sha in {d["stations"]: d["stations_sha"] for d in rows}.items():
        path = source / name
        if not path.is_file():
            failures[name] = "missing"
        elif not path.with_suffix(".npz.ready").is_file():
            failures[name] = "unsealed"
        elif digest(path) != sha:
            failures[name] = "changed"
    return rows, failures


def publish(path, sha, source=None, data=None):
    """Publish only after checking exact identity against the frozen calendar."""
    tmp = path.with_suffix(path.suffix + ".partial")
    ready = path.with_suffix(path.suffix + ".ready")
    if path.exists() or ready.exists() or (source is None) == (data is None):
        raise ValueError("expected an unused path and one source")
    with tmp.open("xb") as stream:
        if source is not None:
            with source.open("rb") as src:
                shutil.copyfileobj(src, stream)
        else:
            np.savez(stream, **data)
    if digest(tmp) != sha:
        raise ValueError(f"cannot reproduce {path.name}")
    os.replace(tmp, path)
    with tmp.open("x") as marker:
        if path.suffix == ".jsonl":
            marker.write(sha + "\n")
    os.replace(tmp, ready)


def recover(root, source, dest):
    rows, failures = scan(source)
    if not failures:
        raise ValueError("no station input needs recovery")
    dest.mkdir(mode=0o700)
    mask = root / "hybrid/network20-ba07284/archive-mask.npz"
    if not mask.with_suffix(".npz.ready").is_file() or digest(mask) != rows[0]["mask_sha"]:
        raise ValueError("unexpected reporting mask")
    if len(list((root / "hybrid").glob("smn_corrected*010h0*.csv"))) != 1:
        raise ValueError("ambiguous or missing observations")
    for start, sl in months():
        name = start.strftime("%Y-%m.npz")
        row = rows[sl.start // 24]
        if row["stations"] != name:
            raise ValueError("inconsistent calendar month")
        if name in failures:
            n = sl.stop - sl.start
            data = station_data(root, mask, start, n)
            publish(dest / name, row["stations_sha"], data=monthly(data, slice(0, n)))
            print(name, failures[name], n, "hours restored", flush=True)
        else:
            publish(dest / name, row["stations_sha"], source=source / name)
    publish(dest / "days.jsonl", CALENDAR, source=source / "days.jsonl")
    if scan(dest) != (rows, {}):
        raise ValueError("incomplete recovery")
    print(len(rows), "days verified", len(failures), "months regenerated")


if __name__ == "__main__":
    recover(*map(Path, sys.argv[1:]))
