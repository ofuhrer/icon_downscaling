"""Compute the frozen speed target and interval maps during one weather cycle."""

from datetime import datetime
import json
from pathlib import Path
import re
import sys

import numpy as np

from .daily import sealed
from .history import predict
from .holdout import SOURCE
from .joint import calibration, recover
from .produce import digest
from .publish import write_text
from .retain_holdout import HICAR


def identity(start, driver, revision, manifest):
    if driver.name != "hybrid-" + revision[:7] or digest(driver / "window.sha256") != manifest:
        raise ValueError("wrong joint driver")
    return specification(start, revision, manifest)


def specification(start, revision, manifest):
    if not re.fullmatch("[0-9a-f]{40}", revision) or not re.fullmatch("[0-9a-f]{64}", manifest):
        raise ValueError("wrong joint driver identity")
    table, fit = calibration(start)
    return dict(
        day=start.isoformat(timespec="hours"),
        revision=revision,
        manifest=manifest,
        hicar=HICAR,
        solver=SOURCE,
        table=table,
        fit=fit,
    )


def check(cycle, expected):
    record = cycle / "inference.json"
    if (
        digest(record) != record.with_suffix(".json.ready").read_text().strip()
        or json.loads(record.read_text()) != expected
    ):
        raise ValueError("different joint inference driver or inputs")


def run(mode, cycle, start, driver, revision, manifest, *paths):
    spec = identity(start, driver, revision, manifest)
    table = driver / (spec["table"] + ".npz")
    if mode == "predict":
        import os

        if not cycle.samefile(Path.cwd()) or len(paths) != 3:
            raise ValueError("expected dedicated working directory and three inputs")
        if prior := os.environ.get("CYCLE_RESTART_DIR"):
            check(Path(prior), spec)
        record = cycle / "inference.json"
        write_text(record, json.dumps(spec, sort_keys=True) + "\n")
        write_text(record.with_suffix(".json.ready"), digest(record) + "\n")
        predict(sealed(cycle, "cycle"), *map(Path, paths), joint_table=table)
    elif mode == "check":
        check(cycle, spec)
        maps = recover(cycle / "maps", sealed(cycle, "posterior"), table, np.arange(24))
        print("verified joint cells", maps["speed"].size, revision, spec["fit"], flush=True)
    else:
        raise ValueError("unknown cycle operation")


if __name__ == "__main__":
    op, path, day, root, rev, sha, *files = sys.argv[1:]
    run(op, Path(path), datetime.fromisoformat(day), Path(root), rev, sha, *files)
