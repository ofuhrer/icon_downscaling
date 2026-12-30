"""Reuse only sealed hourly GP maps in a fresh predictor attempt."""

import os

import numpy as np

from .produce import digest


def checkpoint(folder, when):
    return folder / (str(when).replace(":", "") + ".npz")


def valid(speed, shape):
    if (
        speed.shape != shape
        or speed.dtype != np.float32
        or not np.isfinite(speed).all()
        or np.min(speed) < 0
    ):
        raise ValueError("invalid hourly speed")


def store(folder, when, inputs, speed):
    valid(speed, speed.shape)
    folder.mkdir(exist_ok=True)
    path = checkpoint(folder, when)
    tmp = path.with_suffix(".partial")
    if path.exists():
        raise FileExistsError(path)
    with tmp.open("xb") as f:
        np.savez(f, ending_utc=when, inputs=inputs, speed=speed)
    with np.load(tmp) as check:
        np.testing.assert_array_equal(check["speed"], speed)
        np.testing.assert_array_equal(check["inputs"], inputs)
        np.testing.assert_array_equal(check["ending_utc"], when)
    sha = digest(tmp)
    os.replace(tmp, path)
    tmp.write_text(sha + "\n")
    os.replace(tmp, path.with_suffix(".npz.ready"))


def restore(folder, when, inputs, shape):
    path = checkpoint(folder, when)
    ready = path.with_suffix(".npz.ready")
    if not ready.is_file():
        return None
    if digest(path) != ready.read_text().strip():
        raise ValueError("checkpoint checksum mismatch")
    with np.load(path) as a:
        if a["ending_utc"] != when or not np.array_equal(a["inputs"], inputs):
            raise ValueError("checkpoint identity mismatch")
        v = a["speed"]
        valid(v, shape)
        return v
