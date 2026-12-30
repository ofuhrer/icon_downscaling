"""Require one checksum-verified metadata inventory for every month of a year."""

from calendar import monthrange
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import sys

from .catalogue import cycles
from .produce import digest


def expected(start, days):
    # Independent multiplicities for the frozen solver and predictor requests.
    for day, (avg, hours, endpoints) in cycles(start, days):
        counts = {
            "averages": 2 * len(avg),
            "surface": 10 * len(hours),
            "model": 8 * len(hours),
            "pressure": 6 * len(hours),
            "wind": 160 * len(endpoints),
            "vertical": 81 * len(endpoints),
            "terrain": 81 if endpoints else 0,
        }
        for label, n in counts.items():
            if n:
                yield (str(day.date()), label), n


def validate(groups, start, days):
    want = dict(expected(start, days))
    sizes = Counter()
    for group in groups:
        k = group["date"], group["label"]
        if (
            want.pop(k, None) != group["records"]
            or group["n_missing"]
            or group["missing"]
            or group["bytes"] <= 0
        ):
            raise ValueError(f"incomplete or duplicated family {k}")
        sizes[k[1]] += group["bytes"]
    if want:
        raise ValueError(f"missing family {next(iter(want))}")
    return sizes


def check(year, folders):
    if not 2005 <= year <= 2024 or len(folders) != 12:
        raise ValueError("need twelve monthly catalogues for one archive year")
    total = 0
    sizes = Counter()
    source = None
    days = 0
    for month, folder in enumerate(folders, 1):
        t = datetime(year, month, 1)
        n = monthrange(year, month)[1]
        path = folder / "catalogue.json"
        if path.with_suffix(".json.ready").read_text().strip() != digest(path):
            raise ValueError("catalogue checksum")
        r = json.loads(path.read_text())
        co, hc, begin, length, uenv = (folder / "sources").read_text().splitlines()
        identity = co, hc, uenv
        if source is None:
            source = identity
        if (
            source != identity
            or r["source"] != [co, hc, begin, length, uenv]
            or r["begin"] != t.isoformat()
            or begin != t.isoformat(timespec="hours")
            or r["days"] != n
            or int(length) != n
            or r["missing"]
        ):
            raise ValueError("wrong month, source or incomplete catalogue")
        counts = validate(r["groups"], t, n)
        if (
            sum(counts.values()) != r["bytes"]
            or sum(g["records"] for g in r["groups"]) != r["records"]
        ):
            raise ValueError("wrong inventory total")
        sizes.update(counts)
        days += n
        total += r["records"]
    # Six U,V,W levels per hour occur in predictor and full-column requests.
    # Each interior seam repeats 12 closing and 12 forward averages, the
    # 241 winds at 00 UTC and 81 heights. Other predictors are disjoint.
    unique = total - 6 * 24 * days - 11 * (24 + 241 + 81)
    return dict(
        year=year,
        days=days,
        hours=24 * days,
        source=source,
        entries=total,
        distinct_keys=unique,
        listed_bytes=sum(sizes.values()),
        families=dict(sizes),
    )


def archive(folders):
    """Fail closed on missing, mixed, repeated or extra calendar months."""
    if len(folders) != 240:
        raise ValueError("expected every calendar month from 2005 through 2024")
    years = []
    # Only the batch wrapper changed between the 2019 inventory and
    # the array. The Python readers and the grid specification were identical.
    for i, year in enumerate(range(2005, 2025)):
        r = check(year, folders[12 * i : 12 * (i + 1)])
        version = (
            "e7647946923fb93a03a139a1c95ae341ee68a09b"
            if year == 2019
            else "5dd2f10f08a814f488822768c38a083d2fe5420c"
        )
        if r["source"] != (version, "0294a983bcd7077d8f5ca605cce19d2755deed83", "fdb/5.21:v2"):
            raise ValueError(f"unreviewed catalogue version for {year}")
        years.append(r)
    return summarize(years)


def summarize(years):
    if [y["year"] for y in years] != list(range(2005, 2025)):
        raise ValueError("unexpected year sequence")
    total = {
        k: sum(r[k] for r in years)
        for k in ("days", "hours", "entries", "distinct_keys", "listed_bytes")
    }
    total["distinct_keys"] -= 19 * (24 + 241 + 81)
    # Opening interval substitutes its missing lag. There is no request
    # for the 12 ten-minute components before 2005-01-01T00.
    if (
        total["days"] != 7305
        or total["hours"] != 175320
        or total["entries"] != 7305 * 6729 + 240 * 346 - 12
        or total["distinct_keys"] != 7305 * 6585 + 346 - 12
    ):
        raise ValueError("inconsistent archive coverage")
    return dict(total, years=years)


if __name__ == "__main__":
    folders = list(map(Path, sys.argv[2:]))
    report = archive(folders) if sys.argv[1] == "archive" else check(int(sys.argv[1]), folders)
    print(json.dumps(report, indent=2))
