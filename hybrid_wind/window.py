"""Bind consecutive independent days to published neighbours on Balfrin."""

import argparse
from datetime import datetime
from pathlib import Path

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import inspect
from .daily import sealed
from .edges import compare, edges, product, read
from .daily_product import published
from .holdout import SOURCE, MODEL
from .produce import digest, START, STOP, HOUR
from .retain_holdout import HICAR


def inputs(cycle, start, stations, expected):
    """Check the complete closed hourly posterior before allocating the solver."""
    src = (cycle / "sources").read_text().splitlines()
    if src != [SOURCE, HICAR, start.isoformat(timespec="hours"), "24", stations, MODEL]:
        raise ValueError("wrong cycle")
    weather, post = sealed(cycle, "cycle"), sealed(cycle, "posterior")
    ends = np.datetime64(start, "h") + np.arange(1, 25)
    with np.load(weather) as a, np.load(post) as p:
        if (
            p["policy"] != "observed"
            or p["sources_sha256"] != digest(cycle / "sources")
            or list(p["inputs"][:3]) != [digest(weather), stations, MODEL]
            or not np.array_equal(p["lag_fill"], ends == np.datetime64(START + HOUR))
        ):
            raise ValueError("posterior provenance")
        np.testing.assert_array_equal(a["ids"], p["context"])
        np.testing.assert_array_equal(a["lag_fill"], p["lag_fill"])
        np.testing.assert_array_equal(p["ending_utc"], ends)
        np.testing.assert_array_equal(a["ending_utc"], ends)
        np.testing.assert_array_equal(p["context_count"], expected)
        speed = p["speed"]
        if speed.shape != (24, 1060, 1480) or not np.isfinite(speed).all() or speed.min() < 0:
            raise ValueError("missing or invalid daily posterior")
    print("verified posterior", start, digest(post), flush=True)
    return weather, post


def common(left, right, day):
    m, identity = left
    r, other = right
    first = 1 + (day - START) // HOUR
    if (
        identity != other
        or identity[:2] != (SOURCE, HICAR)
        or m["first_hour"] != first - 24
        or r["first_hour"] != first
        or m["inputs"][0] != r["inputs"][0]
        or m["inputs"][-3:] != r["inputs"][-3:]
        or m["inputs"][25] != r["inputs"][1]
        or any(
            a["hours"] != 24 or a["kind"] != "historical_mlwind" or a.get("forcing") != "direct"
            for a in (m, r)
        )
    ):
        raise ValueError("nonadjacent or incompatible national days")


def neighbours(archive, start, weather, anchor):
    """Require the chosen anchor and compare every other existing neighbour."""
    if anchor not in ("previous", "next"):
        raise ValueError("invalid anchor")
    with np.load(weather) as data:
        current = edges(data, start)
    result = []
    for side, step in (("previous", -1), ("next", 1)):
        day = start + step * 24 * HOUR
        if not START <= day < STOP:
            continue
        path = product(archive, day)
        if side != anchor and not any(
            path.with_suffix(ext).exists()
            for ext in (".nc", ".nc.ready", ".json", ".edges.json", ".edges.json.ready")
        ):
            continue
        if not path.is_file():
            raise FileNotFoundError(path)
        other = read(path, day)
        if step == -1:
            compare(other, current)
        else:
            compare(current, other)
        result.append((day, path))
        print("verified predictors", side, day, flush=True)
    return result


def join(adjacent, start, post, block):
    new, meta, ident = published(block)
    if (
        ident[:2] != (SOURCE, HICAR)
        or meta["first_hour"] != 1 + (start - START) // HOUR
        or meta["hours"] != 24
        or meta["lag_fill"] != [int(start == START)] + [0] * 23
    ):
        raise ValueError("wrong day, source or lag policy")
    target = block / "target.npz"
    with np.load(target) as t:
        if digest(target) != meta["inputs"][26] or t["posterior_sha256"] != digest(post):
            raise ValueError("wrong solver target")
    for day, path in adjacent:
        left = (path, *inspect(path))
        right = (new, meta, ident)
        if day > start:
            left, right = right, left
        midnight = max(day, start)
        common(left[1:], right[1:], midnight)
        with nc.Dataset(left[0]) as a, nc.Dataset(right[0]) as b:
            delta = np.mean(abs(field(b["speed"], 0) - field(a["speed"], -1)))
            if not np.isfinite(delta) or delta == 0:
                raise ValueError("invalid or frozen midnight")
        print(
            "verified join",
            midnight,
            "mean absolute change",
            delta,
            "shared wind",
            right[1]["inputs"][1],
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("cycle", type=Path)
    parser.add_argument("day", type=datetime.fromisoformat)
    parser.add_argument("station")
    parser.add_argument("counts")
    parser.add_argument("block", type=Path, nargs="?")
    parser.add_argument("--anchor", choices=("previous", "next"), default="previous")
    parser.add_argument("--historical", action="store_true")
    args = parser.parse_args()
    start = args.day
    if (
        start != datetime(start.year, start.month, start.day)
        or not START <= start < STOP
        or (not args.historical and start.year != 2019)
    ):
        raise ValueError("day outside selected calendar")

    expected = [int(k) for k in args.counts.split(",")]
    if len(expected) != 24:
        raise ValueError("incomplete station calendar")
    weather, post = inputs(args.cycle, start, args.station, expected)
    adjacent = neighbours(args.archive, start, weather, args.anchor)
    if args.block:
        join(adjacent, start, post, args.block)
