"""Single-hour replay with controlled changes to the mass projection."""

import os
from pathlib import Path
import sys
from time import monotonic

import netCDF4 as nc
import numpy as np
from pyproj import Geod

from preprocessing.hicarprep.rotation import grid_to_earth_wind
from .analysis import field
from .block import DirectDomain
from .daily_product import published
from .lv95 import lattice
from .operational import locate
from .produce import FIELDS, START, HOUR, digest
from .replay import save
from .solver import Terrain, Wind

GRID = "c9b747f0497f3d06c6284ef0163ad01a16d35088db31471c7aca8e51c7f13f96"
CASES = ("fixed_sides", "open_sides", "resistive_top", "uniform_top", "lower", "metric")


def scales(lon, lat, dx):
    """Interpolate geodesic edge lengths to nodes. Extend ends one-sided."""
    geod = Geod(ellps="WGS84")
    out = []
    for axis in (0, 1):
        x, y = (np.moveaxis(a, axis, 0) for a in (lon, lat))
        length = geod.inv(x[:-1], y[:-1], x[1:], y[1:])[2] / dx
        a = np.concatenate((length[:1], (length[1:] + length[:-1]) / 2, length[-1:]))
        out.append(np.moveaxis(a, 0, axis))
    return (out[0] + out[1]) / 2, abs(out[0] - out[1]).max()


def replay(dom, pair, target, variant, scale, *, trace=None):
    mesh = dom.mesh
    if variant == "lower":
        mesh = Terrain(dom.interfaces[:17], dom.z[:16], mesh.dx)
        pair = [Wind(*(getattr(w, k)[:16] for k in ("u", "v", "w", "rho"))) for w in pair]
    speeds = [np.hypot(*mesh.at10(w)) for w in pair]
    mean = (speeds[0] + speeds[1]) / 2
    uv, errors = [], []
    for w, s in zip(pair, speeds):
        result, flux = mesh.balance(
            w,
            target * s / np.maximum(mean, 1e-6),
            0.75,
            increments=True,
            boundary="fixed_sides" if variant in ("lower", "metric") else variant,
            length_factor=scale if variant == "metric" else None,
        )
        uv.append(grid_to_earth_wind(*mesh.at10(result), *dom.rotation))
        errors.append([abs(flux.residual()).max(), abs(result.w).max(), abs(flux.z[-1]).max()])
        if trace is not None:
            trace.append(result.w)
        del result, flux
    uv = np.array(uv)
    speed = np.hypot(uv[:, 0], uv[:, 1]).mean(axis=0)
    u, v = uv.mean(axis=0)
    if not np.isfinite(uv).all() or np.any(speed + 1e-9 < np.hypot(u, v)):
        raise ArithmeticError("invalid surface winds")
    diagnostics = np.max(errors, axis=0)
    if not np.isfinite(diagnostics).all() or diagnostics[0] > 1e-8:
        raise ArithmeticError("projection failed")
    return np.stack([speed, u, v]), diagnostics


def summarize(delta, mask):
    d = delta[:, mask]
    return np.array(
        [
            [v.mean(), np.percentile(v, 95), v.max(), (v > 0.1).mean(), (v > 0.5).mean()]
            for v in (abs(d[0]), np.hypot(*d[1:]))
        ]
    )


def run(root, area, job, i, mode="boundary"):
    block = root / "hybrid" / f"block-{job}"
    path, m, _ = published(block)
    if not 0 <= i < m["hours"] or m["hicar"] != os.environ["HICAR_COMMIT"]:
        raise ValueError("bad index or source")
    start = START + (m["first_hour"] - 1 + i) * HOUR
    dates = [start, start + HOUR]
    paths = [block / t.strftime("%Y%m%dT%H%M%S.npz") for t in dates]
    gp = block / "target.npz"
    if any(not p.with_suffix(".npz.ready").is_file() for p in paths + [gp]):
        raise ValueError("unpublished input")
    dom = DirectDomain(block / "domain.nc")
    hashes = m["inputs"]
    if (
        dom.digest != hashes[0]
        or [digest(p) for p in paths] != hashes[i + 1 : i + 3]
        or digest(gp) != hashes[m["hours"] + 2]
        or [dom.provenance[k] for k in ("weights", "donors", "hhl")] != hashes[-3:]
    ):
        raise ValueError("inputs changed since publication")
    geo = root / "sek2020_v1/grid.npz"
    if digest(geo) != GRID:
        raise ValueError("grid changed")
    with np.load(geo) as grid:
        x, y, cut = lattice({"x": grid["e"], "y": grid["n"]}, area)
        np.testing.assert_array_equal(x, dom.x)
        np.testing.assert_array_equal(y, dom.y)
        inside = grid["swiss"][cut].astype(bool)
        ix, dx = locate(x, grid["sx"])
        iy, dy = locate(y, grid["sy"])
        keep = (dx > 0) & (dy > 0)
        ids = grid["sites"][keep]
    masks = dict(domain=np.ones_like(inside), swiss=inside, core=inside & (dom.support == 1))
    if area == "swiss":
        if inside.sum() != 660634:
            raise ValueError("country mask")
        edge = (
            np.minimum(
                np.minimum(x - x.min(), x.max() - x), np.minimum(y - y.min(), y.max() - y)[:, None]
            )
            + 125
        )
        for lo, hi in [(0, 10000), (10000, 25000), (25000, np.inf)]:
            sub = inside & (edge >= lo) & (edge < hi)
            if sub.any():
                masks[f"from_{lo}"] = sub
    pair = [dom.load(p, t) for p, t in zip(paths, dates)]
    with np.load(gp) as a:
        np.testing.assert_array_equal(a["support"], dom.support.astype(a["support"].dtype))
        base = sum(np.hypot(*dom.mesh.at10(w)) for w in pair) * 0.5
        target = base + a["support"] * (a["speed_m_s"][i] - base)
    with nc.Dataset(path) as f:
        stored = np.stack([field(f[k], i) for k in FIELDS])
    scale, difference = scales(dom.lon, dom.lat, dom.mesh.dx)
    data = dict(
        ids=ids,
        cases=CASES,
        regions=list(masks),
        counts=[v.sum() for v in masks.values()],
        ending_utc=np.datetime64(dates[1]),
        product_sha=digest(path),
        coordinator=m["coordinator"],
        heights=[
            np.percentile(dom.interfaces[k] - dom.interfaces[0], [0, 50, 100]) for k in (24, 16)
        ],
        length_scale=[scale.min(), scale.max(), difference],
    )
    print("inputs", dates, data["heights"], data["length_scale"], data["counts"])
    if mode == "vertical":
        from .vertical_audit import investigate

        investigate(data, dom, pair, paths, target, stored, masks, iy[keep], ix[keep])
        save(Path("sample.npz"), **data)
        return
    if mode != "boundary":
        raise ValueError("unknown sensitivity mode")
    for variant in CASES:
        tick = monotonic()
        flow, diag = replay(dom, pair, target, variant, scale)
        if variant == "fixed_sides":
            np.testing.assert_allclose(flow, stored, atol=2e-5, rtol=0)
            data["restart_error"] = abs(flow - stored).max()
            ref = flow
        data[variant] = flow[:, iy[keep], ix[keep]]
        data[variant + "_diagnostics"] = diag
        data[variant + "_stats"] = np.stack(
            [summarize(flow - ref, mask) for mask in masks.values()]
        )
        print(
            variant, round(monotonic() - tick, 2), diag, "CH speed", data[variant + "_stats"][1, 0]
        )
    save(Path("sample.npz"), **data)


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), *sys.argv[5:])
