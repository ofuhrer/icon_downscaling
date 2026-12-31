"""Check standalone directional checkpoints against an independently verified national day."""

from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sys
from time import monotonic

import netCDF4 as nc
import numpy as np

from .analysis import field
from .checkpoint import restore
from .conditional_grid import CASES
from .corridor_baseline import SAMPLES
from .corridor_maps import checked_maps, identity, NAMES
from .corridor_readback import JOBS, REV
from .daily import sealed
from .envelope import envelope, pack_bounds
from .history import predict
from .holdout import SOURCE, MODEL
from .joint import calibration, table_key
from .produce import digest
from .retain_holdout import HICAR


# Independently checked three-hour files for the two 2020 weather cases.
COMPACT = {"2020-02-11": 6036167, "2020-07-15": 6036168}
COMPACT_REV = "f1203514000b3c2f072aaae705bbf34ada09f73e"


def run(root, day, *, check_serial=False, check_compact=False):
    if check_compact and (
        day not in COMPACT or int(os.environ.get("STOP_AFTER_GP", 0)) not in (1, 3)
    ):
        raise ValueError("expected a short 2020 comparison")
    if check_serial and day != "2023-01-01":
        raise ValueError("serial checkpoint reference covers only 1 January 2023")
    cycle = root / f"data/cycle-{CASES[day][0]}"
    src = (cycle / "sources").read_text().splitlines()
    if len(src) != 6 or src[:4] != [SOURCE, HICAR, day + "T00", "24"] or src[5] != MODEL:
        raise ValueError("wrong reference day")
    repo = root / ("hybrid-" + SOURCE[:7])
    weather = sealed(cycle, "cycle")
    grid = root / "hybrid/withhold-6033154/grid.npz"
    inputs = [weather, repo / (src[4] + ".npz"), repo / (MODEL + ".npz"), grid]
    table = root / "hybrid-f65469e" / (calibration(datetime.fromisoformat(day))[0] + ".npz")
    if not all(x.with_suffix(".npz.ready").is_file() for x in inputs):
        raise ValueError("incomplete model inputs")
    if (
        os.environ.get("CYCLE_RESTART_DIR")
        and Path(os.environ["CYCLE_RESTART_DIR"]).resolve() == Path.cwd()
    ):
        raise ValueError("resume requires a new work folder")
    start = monotonic()
    predict(*inputs, joint_table=table, directional_trees=Path(os.environ["TREE_FILE"]))
    print("candidate inference seconds", monotonic() - start, flush=True)
    stop = int(os.environ.get("STOP_AFTER_GP", "0"))
    if Path("posterior.npz").exists() or Path("candidate.npz.ready").exists() != (stop == 0):
        raise ValueError("invalid finalization")
    reference = root / f"hybrid/check-{JOBS[day]}"
    sample = sealed(reference, "sample")
    if digest(sample) != SAMPLES[day]:
        raise ValueError("unverified reference")
    (wind,) = (reference / "result").glob("*.nc")
    target = reference / "target.npz"
    with (
        np.load(sample) as s,
        np.load(sealed(reference, "evidence")) as e,
        np.load(target) as t,
        nc.Dataset(wind) as w,
    ):
        recipe = json.loads(str(t["recipe"]))
        if (
            recipe["revision"] != REV
            or digest(target) != s["target_sha"]
            or e["sample"] != SAMPLES[day]
            or e["wind"] != digest(wind)
            or digest(reference / "limits.nc") != e["limits"]
            or e["recipe"] != t["recipe"]
            or recipe["source"][:4] != list(map(digest, inputs))
        ):
            raise ValueError("reference mismatch")
        times = t["ending_utc"]
        key = identity(
            table_key(times, table, recipe["source"][:7]), os.environ["COORDINATOR_COMMIT"]
        )
        if not stop:
            with np.load("candidate.npz") as c:
                np.testing.assert_array_equal(c["identity"], key)
                for name in ("ending_utc", "context", "context_count", "lag_fill"):
                    np.testing.assert_array_equal(c[name], t[name])
        native = field(w["station_support"])
        base, corrected = t["speed_m_s"], t["conditional"]
        for h, when in enumerate(times):
            block = restore(Path("maps"), when, key, (len(NAMES), *native.shape))
            if stop and h >= stop:
                if block is not None:
                    raise ValueError("unexpected future map")
                continue
            if block is None:
                raise ValueError("missing directional map")
            gp, center, lo, hi, trial = checked_maps(block)
            if check_serial:
                original = identity(
                    key[:-3], "a265701741ec797ad615dfe8f13bce37b3fecf8f", compact=False
                )
                baseline = restore(root / "hybrid/check-6036143/maps", when, original, block.shape)
                if baseline is None or not np.array_equal(checked_maps(baseline), block):
                    raise ValueError(f"different serial checkpoint at {when}")
            if check_compact:
                original = identity(key[:-3], COMPACT_REV, compact=True)
                baseline = restore(
                    root / f"hybrid/check-{COMPACT[day]}/maps", when, original, block.shape
                )
                if baseline is None:
                    raise ValueError("missing compact control")
                np.testing.assert_array_equal(checked_maps(baseline), block)
                np.testing.assert_array_equal(gp, base[h])
                np.testing.assert_array_equal(trial, corrected[h])
            speed = field(w["speed"], h)
            bounds = envelope(lo.astype(float), hi.astype(float), center.astype(float), speed)
            codes = pack_bounds(*bounds, speed, native)
            if (
                hashlib.sha256(codes.astype("<u2", copy=False).tobytes()).hexdigest()
                != e["hashes"][h]
            ):
                raise ValueError("different packed limits")
            errors = []
            for actual, expected in ((gp, base[h]), (trial, corrected[h])):
                diff = np.abs(actual - expected)
                errors.append(
                    (
                        int(np.count_nonzero(diff)),
                        float(diff.max()),
                        int(np.count_nonzero(diff[native == 1])),
                    )
                )
                if diff.max() > 2e-5 or np.any(diff[native == 1]):
                    raise ValueError(f"changed target {errors}")
            print(
                when,
                "matched limits, target differences (count, max, supported count)",
                errors,
                flush=True,
            )
        if check_compact:
            print("matched all five compact checkpoint fields", stop, flush=True)
        if check_serial:
            print("matched all five serial checkpoint fields", stop or len(times), flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2], check_serial=os.environ.get("CHECK_SERIAL") == "1")
