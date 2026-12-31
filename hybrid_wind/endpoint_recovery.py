"""Verify the two intervals touching a lost interior REA-L forcing endpoint."""

from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
import subprocess
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import inspect
from .block import DirectDomain
from .checkpoint import restore
from .corridor_maps import NAMES as MAPS, checked_maps
from .corridor_stream_audit import receipt
from .envelope import envelope, pack_bounds, NAMES
from .produce import calculate, digest, FIELDS, HOUR, START, period
from .retain_holdout import HICAR
from .season_read import SPARSE
from .season_sample import MINIMUM
from .stream_probe import configure


def gaps(folder, dates, expected):
    """Return endpoint indices and affected interval starts on the original clock."""
    if (
        len(dates) != len(expected)
        or len(dates) < 2
        or any(b - a != HOUR for a, b in zip(dates, dates[1:]))
    ):
        raise ValueError("expected consecutive forcing endpoints")
    bad = {}
    for k, (d, sha) in enumerate(zip(dates, expected, strict=True)):
        p = folder / d.strftime("%Y%m%dT%H%M%S.npz")
        if not p.is_file():
            bad[k] = "missing"
        elif not p.with_suffix(".npz.ready").is_file():
            bad[k] = "unsealed"
        elif digest(p) != sha:
            bad[k] = "changed"
    return bad, [k for k in range(len(dates) - 1) if k in bad or k + 1 in bad]


def replay(s, archive):
    job = 6036876
    start = datetime.fromisoformat(MINIMUM)
    dates = period(start, 24)
    rec, wind, limits = receipt(archive / f"job-{job}", MINIMUM, *SPARSE)
    meta, identity = inspect(wind)
    src = s / f"hybrid/block-{job}"
    target = src / "target.npz"
    maps = s / f"data/cycle-{job}/maps"
    hashes = meta["inputs"]
    if (
        identity[:2] != (SPARSE[0], HICAR)
        or meta["hours"] != 24
        or meta["first_hour"] != 1 + (start - START) // HOUR
        or meta["kind"] != "bounded_trial"
        or digest(wind) != rec["wind"]
        or digest(limits) != rec["limits"]
        or len(hashes) != 30
        or [
            digest(src / name)
            for name in ("domain.nc", "target.npz", "weights.nc", "donors.npy", "HHL.npy")
        ]
        != [hashes[0], *hashes[26:]]
    ):
        raise ValueError("unverified daily control")
    attempt = Path("attempt")
    attempt.mkdir(mode=0o700)
    paths = [attempt / d.strftime("%Y%m%dT%H%M%S.npz") for d in dates]
    for i, path in enumerate(paths):
        if i != 12:
            for p in (path, path.with_suffix(".npz.ready")):
                p.symlink_to(src / p.name)
    expected = hashes[1:26]
    missing, affected = gaps(attempt, dates, expected)
    if missing != {12: "missing"} or affected != [11, 12]:
        raise ValueError("expected one missing noon endpoint")
    print("blocked endpoint and interval starts", missing, affected, flush=True)
    # The smallest direct block has two endpoints. Verify the overlap before reuse.
    fresh = Path("retrieved")
    fresh.mkdir(mode=0o700)
    subprocess.run(
        [
            "uenv",
            "run",
            "--view=rea-l-ch1",
            "fdb/5.21:v2",
            "--",
            "python",
            "-u",
            "-m",
            "hybrid_wind.direct",
            "block",
            str(src / "weights.nc"),
            dates[12].isoformat(timespec="hours"),
            "1",
        ],
        cwd=fresh,
        check=True,
    )
    if (
        gaps(fresh, dates[12:14], expected[12:14]) != ({}, [])
        or [digest(fresh / p) for p in ("donors.npy", "HHL.npy")] != hashes[28:]
    ):
        raise ValueError("archive extraction changed")
    path = paths[12]
    for p in (path, path.with_suffix(".npz.ready")):
        p.symlink_to((fresh / p.name).resolve())
    if gaps(attempt, dates, expected) != ({}, []):
        raise ValueError("incomplete recovery")
    print("all 25 endpoint hashes verified after retrieval", flush=True)
    dom = DirectDomain(src / "domain.nc")
    support = dom.support.astype("f4")
    with np.load(target) as t:
        np.testing.assert_array_equal(t["recipe"], rec["recipe"])
        np.testing.assert_array_equal(t["support"], support)
        ends = t["ending_utc"]
        np.testing.assert_array_equal(ends, np.array(dates[1:], dtype="datetime64[s]"))
        targets = tuple(t[k][11:13].copy() for k in ("speed_m_s", "conditional"))
    with ExitStack() as stack, nc.Dataset(wind) as w, nc.Dataset(limits) as b:
        configure(stack, dom, "cpu")
        b.set_auto_maskandscale(False)
        stream = calculate(dom, paths[11:14], dates[11:14], targets, support)
        for i, (d, out) in zip(affected, stream, strict=True):
            if d != dates[i + 1]:
                raise ValueError("wrong replay hour")
            for k in FIELDS:
                np.testing.assert_array_equal(out[k].astype("f4"), field(w[k], i))
            np.testing.assert_equal(out["max_flux_error"], float(w["max_flux_error"][i]))
            block = restore(maps, ends[i], rec["recipe"], (len(MAPS), *support.shape))
            if block is None:
                raise ValueError("missing station checkpoint")
            checked_maps(block)
            for key, j in enumerate([0, -1]):
                np.testing.assert_array_equal(block[j], targets[key][i - 11])
            speed = out["speed"].astype("f4").astype(float)
            bounds = envelope(*(block[j].astype(float) for j in (2, 3, 1)), speed)
            codes = pack_bounds(*bounds, speed, support)
            for k, name in enumerate(NAMES):
                np.testing.assert_array_equal(codes[k], b[name][i])
            print("exact speed, components, closure and packed limits", d, flush=True)


if __name__ == "__main__":
    replay(Path(sys.argv[1]), Path(sys.argv[2]))
