"""Retain the two shifted predictor comparisons needed across each UTC day boundary."""

from datetime import datetime
import fcntl
import hashlib
import json
from pathlib import Path
import re
import sys

import numpy as np

from .audit import inspect
from .daily import sealed
from .holdout import MODEL, SOURCE
from .produce import digest, START, HOUR
from .publish import write_text
from .retain_holdout import HICAR


def edges(data, start):
    """Hash the same ordered pairs as daily.verify_halo, including station order."""
    times = np.datetime64(start, "s") + np.arange(1, 25) * np.timedelta64(1, "h")
    np.testing.assert_array_equal(data["ending_utc"], times)
    ids = data["ids"].tolist()
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("invalid context")
    current = data["NWP_WSPEED_10M_AV"]

    def pair(t, i, left, right):
        h = hashlib.sha256(json.dumps([t.isoformat(), ids]).encode())
        for values in (left, right):
            if values.shape != (24, len(ids) + 265 * 370) or values.dtype != np.float32:
                raise ValueError("invalid national predictor")
            row = values[i]
            if not np.isfinite(row).all():
                raise ValueError("missing predictor")
            h.update(row.astype("<f4", copy=False).tobytes())
        return h.hexdigest()

    # In the original predictor convention p1h is the earlier hour.
    return dict(
        opening=pair(start, 0, data["NWP_WSPEED_p1h_10M_AV"], current),
        closing=pair(start + 24 * HOUR, -1, current, data["NWP_WSPEED_m1h_10M_AV"]),
    )


def product(archive, start):
    return archive / start.strftime("%Y/%m/%Y%m%dT%H-24h.nc")


def binding(path, start):
    rec = path.with_suffix(".json")
    r = json.loads(rec.read_text())
    if (
        r["filename"] != path.name
        or r["sha256"] != path.with_suffix(".nc.ready").read_text().strip()
        or r["first_utc"] != start.isoformat()
        or r["stop_utc"] != (start + 24 * HOUR).isoformat()
        or r["hours"] != 24
        or r["model_sha256"] != MODEL
        or (r["coordinator"], r["hicar"]) != (SOURCE, HICAR)
        or r["policy"] != "observed"
        or not re.fullmatch(r"cycle-[0-9]+", r["cycle"])
    ):
        raise ValueError("wrong daily publication")
    return dict(receipt=digest(rec), cycle=r["cycle"], weather=r["cycle_sha256"])


def read(path, start):
    file = path.with_suffix(".edges.json")
    if file.with_suffix(".json.ready").read_text().strip() != digest(file):
        raise ValueError("invalid predictor receipt")
    row = json.loads(file.read_text())
    result = {k: row.pop(k) for k in ("opening", "closing")}
    if row != binding(path, start) or not all(
        re.fullmatch("[0-9a-f]{64}", x) for x in result.values()
    ):
        raise ValueError("wrong predictor binding")
    return result


def retain(archive, cycle, start):
    path = product(archive, start)
    meta, identity = inspect(path)
    item = binding(path, start)
    weather = sealed(cycle, "cycle")
    if (
        item["cycle"] != cycle.name
        or item["weather"] != digest(weather)
        or identity[:2] != (SOURCE, HICAR)
        or meta["first_hour"] != 1 + (start - START) // HOUR
        or meta["hours"] != 24
        or meta["kind"] != "historical_mlwind"
        or meta.get("forcing") != "direct"
    ):
        raise ValueError("incompatible predictor source")
    with np.load(weather) as a:
        pair = edges(a, start)
    file = path.with_suffix(".edges.json")
    marker = file.with_suffix(".json.ready")
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if marker.exists() and read(path, start) != pair:
            raise ValueError("conflicting predictor receipt")
        new = write_text(file, json.dumps(dict(item, **pair), sort_keys=True) + "\n")
        write_text(marker, digest(file) + "\n")
        if read(path, start) != pair:
            raise ValueError("predictor receipt readback")
    print(file.name, file.stat().st_size, "bytes, created", new, pair, flush=True)


def compare(previous, current):
    if previous["closing"] != current["opening"]:
        raise ValueError("shifted predictors disagree at midnight")


if __name__ == "__main__":
    root, folder, day = sys.argv[1:]
    retain(Path(root), Path(folder), datetime.fromisoformat(day))
