"""Atomic GP and interval checkpoints with the calibration bound to the UTC day."""

from datetime import datetime
from pathlib import Path
from time import monotonic

import numpy as np

from .checkpoint import restore
from .produce import digest

FIELDS = ("speed", "conditional", "lower", "upper")


def calibration(start):
    from .envelope import EXPANDED, ANNUAL

    if start.year == 2020:
        return EXPANDED, f"q{1 + (start.month - 1) // 3}"
    return ANNUAL, "expanded"


def table_key(ends, table, identity):
    if len(ends) != 24:
        raise ValueError("joint inference requires a complete day")
    day = (ends[0] - np.timedelta64(1, "h")).astype("datetime64[D]")
    np.testing.assert_array_equal(ends, day.astype("datetime64[h]") + np.arange(1, 25))
    sha, fit = calibration(datetime.fromisoformat(str(day)))
    if not table.with_suffix(".npz.ready").is_file() or digest(table) != sha:
        raise ValueError("wrong joint calibration")
    return [*identity, "joint-v1", sha, fit]


def checked(block):
    if (
        block.ndim != 3
        or block.shape[0] != len(FIELDS)
        or not np.isfinite(block).all()
        or np.any(block < 0)
        or np.any(block[2] > block[1])
        or np.any(block[1] > block[3])
        or np.any(block[2] >= block[3])
    ):
        raise ValueError("invalid joint checkpoint")
    return block


def recover(folder, posterior, table, hours):
    """Recover statistics only after confirming the central field matches the posterior."""
    with np.load(posterior) as p:
        ends = p["ending_utc"]
        identity = [
            *p["inputs"],
            p["exposure_sha256"].item(),
            p["sources_sha256"].item(),
            p["policy"].item(),
        ]
        key = table_key(ends, table, identity)
        speed = p["speed"][hours]
        if (
            identity[-1] != "observed"
            or not len(hours)
            or np.any(np.diff(hours) != 1)
            or hours[0] < 0
            or hours[-1] >= 24
        ):
            raise ValueError("invalid joint window")
        data = {k: np.empty_like(speed) for k in FIELDS[1:]}
        for i, hour in enumerate(hours):
            block = restore(folder, ends[hour], key, (len(FIELDS), *speed.shape[1:]))
            if block is None:
                raise ValueError("missing joint checkpoint")
            np.testing.assert_array_equal(checked(block)[0], speed[i])
            for k, field in zip(FIELDS[1:], block[1:], strict=True):
                data[k][i] = field
        return dict(speed=speed, identity=identity, **data)


def inference(weather, stations, model, grid, table, post, hours):
    """Engineering replay on closed predictors with a separate output directory."""
    from .history import predict
    import os

    start = monotonic()
    predict(weather, stations, model, grid, joint_table=table)
    elapsed = monotonic() - start
    stop = int(os.environ.get("STOP_AFTER_GP", "0"))
    target = Path("posterior.npz")
    if stop:
        if target.exists() or stop != len(hours) or hours[0] != 0:
            raise ValueError("inconsistent forced interruption")
    elif (
        len(hours) != 24
        or not target.with_suffix(".npz.ready").is_file()
        or digest(target) != digest(post)
    ):
        raise ValueError("posterior drift")
    tick = monotonic()
    result = recover(Path("maps"), post, table, hours)
    print("joint inference, map readback seconds", elapsed, monotonic() - tick, flush=True)
    return result
