"""Check consecutive national days before scoring them as a continuous series."""

from datetime import datetime
import json
import re

import numpy as np

from .corridor_stream_sites import join
from .daily import sealed
from .produce import digest, HOUR, START
from .retain_holdout import HICAR
from .season_read import source


def validate(day, record, forecast, trace):
    revision, manifest = source(day, record["job"])
    (meta, ident), edges = record["checked"]
    start = datetime.fromisoformat(day)
    if (
        record["day"] != day
        or record["job"] <= 0
        or (forecast["revision"], forecast["manifest"]) != (revision, manifest)
        or (forecast["product_sha"], forecast["limits_sha"]) != (record["wind"], record["limits"])
        or len(ident) != 4
        or ident[:2] != [revision, HICAR]
        or meta["coordinator"] != revision
        or meta["hicar"] != HICAR
        or meta["first_hour"] != 1 + (start - START) // HOUR
        or len(meta["inputs"]) != 30
        or any(not re.fullmatch("[0-9a-f]{64}", edges[k]) for k in ("opening", "closing"))
    ):
        raise ValueError("unexpected daily identity, clock or boundary")
    np.testing.assert_array_equal(meta["context_count"], forecast["counts"])
    for data in (forecast, trace):
        np.testing.assert_array_equal(
            data["ending_utc"], np.datetime64(day, "h") + np.arange(1, 25)
        )
    np.testing.assert_array_equal(trace["ids"], forecast["ids"])
    uv = trace["uv"]
    if uv.shape != (25, 2, 48) or not np.isfinite(uv).all():
        raise ValueError("missing remapped endpoints")
    return record["checked"], revision, forecast["ids"], uv[0], uv[-1]


def link(previous, current):
    left, rev, ids, _, last = previous
    right, new, sites, first, _ = current
    join(left, right, revisions=(rev, new))
    np.testing.assert_array_equal(ids, sites)
    np.testing.assert_array_equal(last, first)


def verify(folder, days):
    if len(days) < 2:
        raise ValueError("expected a continuous interval")
    prior = None
    jobs = []
    for day in days:
        path = folder / (day + ".boundary.json")
        if digest(path) != path.with_suffix(".json.ready").read_text().strip():
            raise ValueError("unverified daily boundary")
        record = json.loads(path.read_text())
        src = sealed(folder, day)
        with np.load(src) as forecast, np.load(sealed(folder / "trace", day)) as trace:
            if trace["site_sha"] != digest(src):
                raise ValueError("trace and forecast differ")
            current = validate(day, record, forecast, trace)
        if prior is not None:
            link(prior, current)
        jobs.append(record["job"])
        prior = current
    if len(set(jobs)) != len(days):
        raise ValueError("repeated producer")
    print("checked consecutive hours, joins, jobs", 24 * len(days), len(days) - 1, jobs)
