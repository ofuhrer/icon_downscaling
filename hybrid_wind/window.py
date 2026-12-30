"""Bind consecutive independent days to their published predecessor on Balfrin."""

from datetime import datetime
import json
from pathlib import Path
import re
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import inspect
from .daily import sealed, verify_halo
from .daily_product import published
from .holdout import SOURCE, MODEL
from .produce import digest, START, HOUR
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
            or np.any(p["lag_fill"])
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


def join(archive, root, start, weather, post, block):
    """Validate both shifted predictors, raw midnight winds and the archived join."""
    prev = start - 24 * HOUR
    path = archive / prev.strftime("%Y/%m/%Y%m%dT%H-24h.nc")
    record = json.loads(path.with_suffix(".json").read_text())
    if not re.fullmatch(r"cycle-[0-9]+", record["cycle"]):
        raise ValueError("invalid predecessor")
    prior = sealed(root / "data" / record["cycle"], "cycle")
    if (
        record["sha256"] != path.with_suffix(".nc.ready").read_text().strip()
        or record["cycle_sha256"] != digest(prior)
        or record["first_utc"] != prev.isoformat()
        or record["model_sha256"] != MODEL
    ):
        raise ValueError("predecessor provenance")
    with np.load(prior) as a, np.load(weather) as b:
        verify_halo(a, b)
    new, meta, ident = published(block)
    common(inspect(path), (meta, ident), start)
    target = block / "target.npz"
    with np.load(target) as t:
        if digest(target) != meta["inputs"][26] or t["posterior_sha256"] != digest(post):
            raise ValueError("wrong solver target")
    with nc.Dataset(path) as a, nc.Dataset(new) as b:
        old = field(a["speed"], -1)
        current = field(b["speed"], 0)
        delta = np.mean(abs(current - old))
        if delta == 0:
            raise ValueError("frozen midnight")
    print("verified join", start, "mean absolute change", delta, "shared wind", meta["inputs"][1])


if __name__ == "__main__":
    base, archive, cycle, day, station, counts, *block = sys.argv[1:]
    start = datetime.fromisoformat(day)
    if start.year != 2019 or start != datetime(start.year, start.month, start.day):
        raise ValueError("expected start of a 2019 UTC day")
    expected = [int(k) for k in counts.split(",")]
    if len(expected) != 24:
        raise ValueError("incomplete station calendar")
    weather, post = inputs(Path(cycle), start, station, expected)
    if block:
        join(Path(archive), Path(base), start, weather, post, Path(*block))
