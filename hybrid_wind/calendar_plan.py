"""Prepare private monthly station packages and a daily calendar without submitting jobs."""

from calendar import monthrange
from datetime import datetime
import json
import os
from pathlib import Path
import sys
import numpy as np
from .history import station_data
from .produce import START, STOP, HOUR, digest
from .replay import save


def months():
    offset = 0
    for y in range(START.year, STOP.year):
        for m in range(1, 13):
            t = datetime(y, m, 1)
            n = monthrange(y, m)[1] * 24
            if t != START + offset * HOUR or not 672 <= n <= 744:
                raise ValueError("month boundary")
            yield t, slice(offset, offset + n)
            offset += n
    if START + offset * HOUR != STOP:
        raise ValueError("incomplete calendar")


def monthly(data, sl):
    # Preserve the station-major byte layout of history.pack for hash-based retries.
    return dict(data, y=np.asfortranarray(data["y"][sl]), ending_utc=data["ending_utc"][sl])


def publish(path, subset):
    ready = path.with_suffix(".npz.ready")
    if ready.exists():
        with np.load(path) as a:
            if set(a.files) != set(subset):
                raise ValueError("incompatible station input")
            for k, v in subset.items():
                np.testing.assert_array_equal(a[k], v)
        return False
    if path.exists() or path.with_suffix(".partial.npz").exists():
        raise ValueError("unsealed package, use a fresh directory")
    save(path, **subset)
    return True


def build(root, mask, folder):
    folder.mkdir(exist_ok=True, mode=0o700)
    data = station_data(root, mask, START, (STOP - START) // HOUR)
    days = []
    used = 0
    new = 0
    for t, sl in months():
        part = monthly(data, sl)
        path = folder / t.strftime("%Y-%m.npz")
        new += publish(path, part)
        used += path.stat().st_size
        counts = np.isfinite(part["y"]).sum(1)
        sha = digest(path)
        for h in range(0, len(counts), 24):
            start = t + h * HOUR
            if start != START + len(days) * 24 * HOUR:
                raise ValueError("missing or repeated day")
            days.append(
                dict(
                    begin=start.isoformat(timespec="hours"),
                    intervals=24,
                    stations=path.name,
                    stations_sha=sha,
                    mask_sha=data["mask_sha"],
                    min_reports=int(counts[h : h + 24].min()),
                    max_reports=int(counts[h : h + 24].max()),
                )
            )
    if len(days) != 7305 or days[-1]["begin"] != "2024-12-31T00":
        raise ValueError("unexpected day count")
    schedule = folder / "days.jsonl"
    marker = folder / "days.jsonl.ready"
    text = "".join(json.dumps(d, sort_keys=True) + "\n" for d in days)
    if marker.exists():
        if marker.read_text().strip() != digest(schedule) or schedule.read_text() != text:
            raise ValueError("changed calendar")
    else:
        temp = folder / "days.partial"
        with temp.open("x") as f:
            f.write(text)
        if [json.loads(s) for s in temp.read_text().splitlines()] != days:
            raise ValueError("calendar write")
        if schedule.exists():
            raise ValueError("unsealed calendar")
        os.replace(temp, schedule)
        temp.write_text(digest(schedule) + "\n")
        os.replace(temp, marker)
    print("new packages, days, package bytes, calendar sha", new, len(days), used, digest(schedule))
    print("endpoint packages", days[0]["stations_sha"], days[-1]["stations_sha"])


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
