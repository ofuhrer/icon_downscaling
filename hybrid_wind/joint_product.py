"""Publish speed bounds from a closed joint cycle, or audit from durable files only."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
from time import monotonic

import netCDF4 as nc
import numpy as np

from .analysis import field
from .daily import sealed
from .edges import binding, product, read
from .envelope import store
from .envelope_archive import audit, signature
from .joint import recover
from .joint_cycle import check, identity, specification
from .produce import digest
from .publish import transfer


def maps(cycle, driver, wind, start, spec):
    check(cycle, identity(start, driver, spec["revision"], spec["manifest"]))
    link = binding(wind, start)
    post = sealed(cycle, "posterior")
    receipt = json.loads(wind.with_suffix(".json").read_text())
    if (
        cycle.name != link["cycle"]
        or digest(sealed(cycle, "cycle")) != link["weather"]
        or digest(post) != receipt["posterior_sha256"]
    ):
        raise ValueError("wrong cycle for published wind")
    with np.load(post) as p, nc.Dataset(wind) as w:
        if p["sources_sha256"] != digest(cycle / "sources"):
            raise ValueError("wrong posterior source")
        for k in ("x", "y", "lag_fill", "context_count"):
            np.testing.assert_array_equal(p[k], field(w[k]))
        np.testing.assert_array_equal(p["ending_utc"], np.datetime64(start, "h") + np.arange(1, 25))
    return recover(cycle / "maps", post, driver / (spec["table"] + ".npz"), np.arange(24))


def publish(wind, target, sig, result, work):
    path = work / "envelope.nc"
    with nc.Dataset(wind) as source:
        _, hashes, peak, checksum = store(
            path, source, np.arange(24), json.dumps(sig, sort_keys=True), result
        )
    record = audit(path, wind, sig)
    if record["sha256"] != checksum or record["hashes"] != hashes.tolist():
        raise ValueError("changed packed bounds")
    copied = transfer(path, target.parent, record)
    print("published", target.name, copied, "max rounding", peak, flush=True)
    return record


def process(root, archive, start, revision, manifest, writer, inputs=None, *, capture=None):
    tick = monotonic()
    if not re.fullmatch("[0-9a-f]{40}", writer) or start != datetime(
        start.year, start.month, start.day
    ):
        raise ValueError("invalid writer or partial day")
    wind = product(root / archive, start)
    read(wind, start)
    spec = specification(start, revision, manifest)
    sig = signature(wind, start, revision=writer)
    sig.update(mode="window", inference=spec)
    target = root / "envelope_window_v1" / archive / start.strftime("%Y/%m/%Y%m%dT00/envelope.nc")
    expected = None
    if inputs is not None:
        cycle, driver, work = inputs
        result = maps(cycle, driver, wind, start, spec)
        expected = publish(wind, target, sig, result, work)
    record = audit(target, wind, sig, capture=capture)
    if record != json.loads(target.with_suffix(".json").read_text()) or (
        expected is not None and record != expected
    ):
        raise ValueError("inconsistent envelope receipt")
    print(
        start.date(),
        "verified",
        len(record["hashes"]),
        target.stat().st_size,
        record["sha256"],
        monotonic() - tick,
        flush=True,
    )
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("archive", choices=("calendar_pilot_27e992e", "pilot_27e992e"))
    parser.add_argument("start", type=datetime.fromisoformat)
    parser.add_argument("revision")
    parser.add_argument("manifest")
    parser.add_argument("writer")
    parser.add_argument("--inputs", nargs=3, type=Path, metavar=("CYCLE", "DRIVER", "WORK"))
    process(**vars(parser.parse_args()))
