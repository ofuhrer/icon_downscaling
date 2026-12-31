"""Small controls for replay-only interpolation and one-step prefetch."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import subprocess

import numpy as np
import pytest

from hybrid_wind.direct import interpolate
from hybrid_wind.stream_probe import columns, prefetch


def test_ordered_stream():
    calls = []

    def load(p, d):
        calls.append((p, d))
        if d == 2:
            raise OSError("failed read")
        return d

    with ThreadPoolExecutor(1) as pool:
        get = prefetch(load, ["a", "b", "c"], [0, 1, 2], pool)
        assert get("a", 0) == 0
        with pytest.raises(ValueError, match="order"):
            get("c", 2)
        assert get("b", 1) == 1
        with pytest.raises(OSError, match="failed read"):
            get("c", 2)
    assert calls == [("a", 0), ("b", 1), ("c", 2)]


def test_vertical_probe(tmp_path):
    compiler = shutil.which("g++-16") or shutil.which("g++")
    if not compiler:
        pytest.skip("requires C++ compiler")
    src = Path(__file__).resolve().parents[1] / "hybrid_wind/remap_probe.cu"
    lib = tmp_path / "remap.so"
    subprocess.run(
        [
            compiler,
            "-std=c++17",
            "-O3",
            "-ffp-contract=off",
            "-x",
            "c++",
            "-shared",
            "-fPIC",
            str(src),
            "-o",
            str(lib),
        ],
        check=True,
    )
    f = columns(lib)
    rng = np.random.default_rng(25)
    g = rng.uniform(10, 20, (81, 8, 10)).cumsum(axis=0)
    t = rng.uniform(3, 17, (28, 8, 10)).cumsum(axis=0) + rng.uniform(-20, 100, (8, 10))
    for wind in [True, False]:
        v = rng.normal(size=g[int(wind) :].shape)
        np.testing.assert_array_equal(f(g, v, t, wind), interpolate(g, v, t, wind))
        with pytest.raises(RuntimeError):
            f(g, v, t + 2000, wind)
        with pytest.raises(ValueError):
            f(g, v[:-1], t, wind)
