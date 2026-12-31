"""Replay-only alternatives to the frozen remap and sequential endpoint reader."""

from concurrent.futures import ThreadPoolExecutor
import ctypes as ct
from pathlib import Path
from unittest.mock import patch

import numpy as np

from hybrid_wind import direct


def columns(lib, op=None):
    """CPU vertical only or both interpolations together on one GPU."""
    module = ct.CDLL(str(Path(lib).resolve()))
    use_gpu = op is not None
    kernel = module.remap if use_gpu else module.vertical
    kernel.argtypes = [ct.c_int] * (6 if use_gpu else 4) + [ct.c_void_p] * (6 if use_gpu else 4)
    kernel.restype = ct.c_int
    if use_gpu:
        ix = np.ascontiguousarray(op.donor_index, dtype=np.int64)
        weight = np.ascontiguousarray(op.weight, dtype=np.float64)
        if ix.ndim != 2 or ix.shape != weight.shape or not ix.size or ix.min() < 0:
            raise ValueError("invalid donor map")
        last = ix.max()

    def interpolate(height, values, target, wind):
        g, v, t = (np.ascontiguousarray(a, dtype=np.float64) for a in (height, values, target))
        w = int(wind)
        nz, nt = len(g) - w, len(t) - w
        n = int(np.prod(g.shape[1:]))
        if (
            g.ndim != 3
            or t.ndim != 3
            or g.shape[1:] != t.shape[1:]
            or w not in (0, 1)
            or nz < 2
            or nt < 1
            or n < 1
        ):
            raise ValueError("bad vertical dimensions")
        y = np.empty_like(t[w:])
        sizes = [n, nz, nt, w]
        arrays = [g, v, t, y]
        if use_gpu:
            if v.ndim != 2 or len(v) != nz or v.shape[1] <= last or ix.shape[0] != n:
                raise ValueError("bad source dimensions")
            sizes.extend((ix.shape[1], v.shape[1]))
            arrays.extend((ix, weight))
        elif v.shape != g[w:].shape:
            raise ValueError("bad field dimensions")
        if any(a.size >= 2**31 for a in arrays) or n * nz >= 2**31:
            raise ValueError("too many elements")
        result = kernel(*sizes, *(a.ctypes.data for a in arrays))
        if result:
            raise RuntimeError(f"remapping failure {result}")
        return y

    return interpolate


def prefetch(load, paths, dates, executor):
    """Read at most one extra state while the main thread projects and writes."""
    pending = None
    i = 0

    def next_state(path, date):
        nonlocal pending, i
        if (path, date) != (paths[i], dates[i]):
            raise ValueError("out-of-order prefetch")
        state = load(path, date) if pending is None else pending.result()
        i += 1
        pending = executor.submit(load, paths[i], dates[i]) if i < len(paths) else None
        return state

    return next_state


def configure(stack, dom, mode):
    if mode == "original":
        return
    if mode not in ("cpu", "gpu"):
        raise ValueError("unknown remap")
    fn = columns("remap.so", dom.op if mode == "gpu" else None)
    if mode == "gpu":
        # Pass native data through to the combined CUDA operation.
        def defer(self, source, *, monotone=False, backend):
            if self is not dom.op or monotone != (len(source) == len(dom.geom) - 1):
                raise ValueError("unexpected remap")
            return source

        stack.enter_context(patch.object(type(dom.op), "apply", defer))
    stack.enter_context(patch.object(direct, "interpolate", fn))


def overlap(stack, dom, paths, dates):
    pool = stack.enter_context(ThreadPoolExecutor(max_workers=1))
    stack.enter_context(patch.object(dom, "load", prefetch(dom.load, paths, dates, pool)))


def live_reader(stack, block, dates, paths, expected, order):
    """Replay against new strict archive reads. Never expose partial endpoints."""
    import subprocess
    from time import perf_counter, sleep

    from hybrid_wind.produce import digest

    work = Path("fresh")
    work.mkdir()
    begin = perf_counter()
    log = stack.enter_context((work / "extract.log").open("x"))
    job = stack.enter_context(
        subprocess.Popen(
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
                str((block / "weights.nc").resolve()),
                dates[0].isoformat(timespec="hours"),
                str(len(paths) - 1),
            ],
            cwd=work,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    )

    def check():
        if job.wait() != 0:
            raise RuntimeError("archive read failed, see fresh/extract.log")
        for k, name in enumerate(("donors.npy", "HHL.npy")):
            if digest(work / name) != expected[-2 + k]:
                raise ValueError("different static inputs")

    if order == "serial":
        check()

    hashes = dict(zip(paths, expected[1 : 1 + len(paths)], strict=True))

    def wrap(dom):
        read = dom.load

        def checked(path, time):
            fresh = work / path.name
            start = perf_counter()
            ready = fresh.with_suffix(".npz.ready")
            while not ready.is_file():
                if job.poll() is not None and not ready.is_file():
                    raise RuntimeError("missing endpoint, see fresh/extract.log")
                sleep(0.1)
            if digest(fresh) != hashes[path]:
                raise ValueError("changed archive endpoint")
            print(
                "fresh",
                time.isoformat(),
                "elapsed",
                round(perf_counter() - begin, 3),
                "wait+hash",
                round(perf_counter() - start, 3),
                flush=True,
            )
            return read(fresh, time)

        stack.enter_context(patch.object(dom, "load", checked))

    return wrap, check
