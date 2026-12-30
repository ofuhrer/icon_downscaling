"""Replay retained development blocks with a single change to the terrain increment."""

from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
import os
import sys
from time import monotonic

import netCDF4 as nc
import numpy as np

from .analysis import field
from .block import DirectDomain
from .boundary import GRID, replay, summarize
from .daily import sealed
from .daily_product import published
from .lv95 import lattice
from .operational import locate
from .produce import FIELDS, START, HOUR, digest, period
from .replay import save
from .vertical_audit import normal_adjustment, peaks, raw


def segments(n, workers):
    if not 1 <= workers <= min(n, 6) or n > 24 or n % workers:
        raise ValueError("expected equal contiguous chunks")
    size = n // workers
    return [(i, i + size) for i in range(0, n, size)]


def load(dom, path, t):
    state = dom.load(path, t)
    normal = normal_adjustment(state, raw(dom, path, state).w, dom.z, dom.mesh.dx)
    return state, normal


def sample(dom, left, right, gp, support, inside, iy, ix, stored):
    flows = []
    row = {}
    for label, pair in zip(("control", "normal"), zip(left, right)):
        base = sum(np.hypot(*dom.mesh.at10(w)) for w in pair) * 0.5
        if label == "control":
            original = base
            target = base + support * (gp - base)
        else:
            target = target + (base - original) * (1 - support)
        trace = []
        flow, diag = replay(dom, pair, target, "fixed_sides", None, trace=trace)
        if label == "control":
            row["restart"] = abs(flow - stored).max()
            np.testing.assert_allclose(flow, stored, rtol=0, atol=2e-5)
        w = peaks(trace)[inside]
        row[label + "_w"] = np.r_[
            np.percentile(w, [99, 99.9, 100]), (w > 20).sum(), (w > 40).sum(), (w > 60).sum()
        ]
        row[label + "_speed"] = np.percentile(flow[0, inside], [99, 99.9, 100])
        row[label + "_diag"] = diag
        row[label] = flow[:, iy, ix]
        flows.append(flow)
        del trace
    row["change"] = summarize(flows[1] - flows[0], inside)
    return row


def chunk(block, times, m, area, geo, products, begin, stop):
    dom = DirectDomain(block / "domain.nc")
    if (
        dom.digest != m["inputs"][0]
        or [dom.provenance[k] for k in ("weights", "donors", "hhl")] != m["inputs"][-3:]
    ):
        raise ValueError("changed static or remap")
    with np.load(geo) as grid:
        x, y, cut = lattice(dict(x=grid["e"], y=grid["n"]), area)
        np.testing.assert_array_equal(dom.x, x)
        np.testing.assert_array_equal(dom.y, y)
        inside = grid["swiss"][cut].astype(bool)
        if area == "swiss" and inside.sum() != 660634:
            raise ValueError("invalid mask")
        ix, dx = locate(x, grid["sx"])
        iy, dy = locate(y, grid["sy"])
        ok = (dx > 0) & (dy > 0)
        ids = grid["sites"][ok]
    with np.load(block / "target.npz") as a:
        np.testing.assert_array_equal(a["ending_utc"], np.array(times[1:], dtype="datetime64[s]"))
        support = a["support"]
        np.testing.assert_array_equal(support, dom.support.astype("f4"))
        if (
            set(a["context"]) & set(ids)
            or a["policy"] != "observed"
            or a["domain_sha256"] != dom.digest
        ):
            raise ValueError("wrong conditioning")
        targets = a["speed_m_s"][begin:stop].copy()

    def endpoint(idx):
        p = block / times[idx].strftime("%Y%m%dT%H%M%S.npz")
        if not p.with_suffix(".npz.ready").exists() or digest(p) != m["inputs"][1 + idx]:
            raise ValueError("invalid endpoint")
        return load(dom, p, times[idx])

    rows = []
    left = endpoint(begin)
    for idx in range(begin, stop):
        tick = monotonic()
        right = endpoint(idx + 1)
        stored = np.load(products / f"{idx}.npy", mmap_mode="r")
        row = sample(
            dom, left, right, targets[idx - begin], support, inside, iy[ok], ix[ok], stored
        )
        row["index"] = idx
        print(
            "hour",
            idx + 1,
            "seconds",
            round(monotonic() - tick, 2),
            "control W",
            row["control_w"][2],
            "normal W",
            row["normal_w"][2],
            flush=True,
        )
        rows.append(row)
        left = right
    return ids, rows


def run(root, area, job, reference, workers):
    block = root / "hybrid" / f"block-{job}"
    path, m, _ = published(block)
    geo = root / "sek2020_v1/grid.npz"
    target = block / "target.npz"
    n = m["hours"]
    if (
        m["hicar"] != os.environ["HICAR_COMMIT"]
        or digest(geo) != GRID
        or not target.with_suffix(".npz.ready").is_file()
        or digest(target) != m["inputs"][n + 2]
        or (area, n) not in (("cha", 2), ("swiss", 24))
    ):
        raise ValueError("wrong configuration")
    times = period(START + (m["first_hour"] - 1) * HOUR, n)
    products = Path("reference")
    products.mkdir()
    with nc.Dataset(path) as f:
        for i in range(n):
            np.save(products / f"{i}.npy", np.stack([field(f[k], i) for k in FIELDS]).astype("f4"))
    with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as pool:
        futures = [
            pool.submit(chunk, block, times, m, area, geo, products, *s)
            for s in segments(n, workers)
        ]
        results = [f.result() for f in futures]
    ids = results[0][0]
    rows = []
    for names, part in results:
        np.testing.assert_array_equal(ids, names)
        rows.extend(part)
    data = {k: np.stack([r[k] for r in rows]) for k in rows[0]}
    np.testing.assert_array_equal(data.pop("index"), np.arange(n))
    ref = sealed(root / "hybrid" / f"boundary-{reference}", "sample")
    ends = np.array(times[1:], dtype="datetime64[s]")
    with np.load(ref) as a:
        (i,) = np.flatnonzero(ends == a["ending_utc"])
        np.testing.assert_array_equal(a["ids"], ids)
        if a["product_sha"] != digest(path):
            raise ValueError("different control")
        for label, key in (("control", "fixed_sides"), ("normal", "normal")):
            np.testing.assert_allclose(data[label][i], a[key], atol=1e-8, rtol=0)
            index = list(a["stages"]).index(key)
            np.testing.assert_allclose(
                data[label + "_w"][i], a["w_summary"][index, 1:7], atol=1e-8, rtol=0
            )
        np.testing.assert_allclose(data["change"][i], a["normal_stats"][1], atol=1e-8, rtol=0)
        save(
            Path("sample.npz"),
            ids=ids,
            ending_utc=ends,
            product_sha=a["product_sha"],
            reference_sha=digest(ref),
            **data,
        )
    print("reference hour", i + 1, "matched, max control discrepancy", data["restart"].max())


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2], *map(int, sys.argv[3:]))
