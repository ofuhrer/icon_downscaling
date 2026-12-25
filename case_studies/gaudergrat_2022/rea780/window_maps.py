"""Self-contained native-grid comparison. Run from the local windows/ staging directory."""
from pathlib import Path
import argparse
import base64
import hashlib
import json
import os
import zlib

import matplotlib.pyplot as plt
import numpy as np
from pyproj import Transformer
from matplotlib.tri import Triangulation

from snapshots import geometry, pack, PALETTE, HOURS as ORIGINAL

HOURS = np.r_[13:22, 33:42]
HIGHLIGHTS = np.searchsorted(HOURS, ORIGINAL)


def encode(x, dtype):
    return base64.b64encode(zlib.compress(np.asarray(x, dtype=dtype).tobytes(), 6)).decode()


def regular(dx, cores, partial):
    previous = cores / "snapshots"
    h = dict(np.load(f"speed-{dx}.npz"))
    np.testing.assert_array_equal(h["hours"], HOURS)
    np.testing.assert_array_equal(h["axis"], np.arange(-16000, 16001, dx))
    if dx > 250:
        assert h["speed"].shape == (18, len(h["axis"]), len(h["axis"]))
        crs = str(np.load(next(cores.glob("core-6011061-*.npz")))["crs"])
    else:
        with np.load(previous / f"speed-{dx}.npz") as ref:
            np.testing.assert_array_equal(h["speed"][HIGHLIGHTS], ref["speed"])
        with np.load(next(cores.glob(f"core-{int(h['job'])}-*.npz"))) as c:
            assert h["revision"] == c["model"]
            j = np.searchsorted(h["axis"], c["axis8"])
            s = np.hypot(c["u10"], c["v10"])
            for i, hour in enumerate(HOURS):
                k = hour * 12
                a = (.5 * (s[k] + s[k-12]) + s[k-11:k].sum(0)) / 12
                np.testing.assert_allclose(h["speed"][i][np.ix_(j, j)], a, atol=1e-6)
            crs = str(c["crs"])
    result = {f"H{dx}": dict(base=[-16000-dx/2]*2, nx=len(h["axis"]), data=[pack(h["speed"])])}
    path = previous / f"mlwind-{dx}-windows.npz"
    if partial and not path.with_suffix(".ready").exists():
        return crs, result
    assert path.with_suffix(".ready").exists()
    m = dict(np.load(path))
    np.testing.assert_array_equal(m["t"], HOURS + 20448)
    x, y = np.unique(m["x"]), np.unique(m["y"])
    assert (np.diff(x) == dx).all() and (np.diff(y) == dx).all()
    np.testing.assert_array_equal(np.meshgrid(x, y), [m[k].reshape(len(y), -1) for k in ("x", "y")])
    if dx > 250:
        for k in ["full", "withheld"]:
            assert m[k].shape == (18, len(x)*len(y))
        # Validate the coarse buffered LV95 grids against the actual map limits.
        lo = [x[0]-dx/2, y[0]-dx/2]
        hi = [x[-1]+dx/2, y[-1]+dx/2]
        corners = Transformer.from_crs(crs, 2056, always_xy=True).transform(
            [-16000, 16000, 16000, -16000], [-16000, -16000, 16000, 16000])
        assert all(min(c) > lower and max(c) < upper for c, lower, upper in zip(corners, lo, hi))
    else:
        with np.load(previous / f"mlwind-{dx}-domain.npz") as ref, np.load(cores / f"mlwind-{dx}.npz") as old:
            n = (4000 // dx)**2
            ix = np.searchsorted(x, old["x"][:n]) + len(x)*np.searchsorted(y, old["y"][:n])
            for k in ["full", "withheld"]:
                np.testing.assert_allclose(m[k][:, ix], old[k][HOURS, :n], atol=.0001)
                np.testing.assert_allclose(m[k][HIGHLIGHTS], ref[k], atol=.0001)
            if dx == 250:
                np.testing.assert_array_equal(m["delivered"][HIGHLIGHTS], ref["delivered"])
    result[f"M{dx}"] = dict(base=[x[0]-dx/2, y[0]-dx/2], nx=len(x),
                            data=[pack(m[k]) for k in ("delivered" if dx == 250 else "full", "withheld")])
    return crs, result


def icon(dom, crs, relaxed, cores):
    tag = "R" if relaxed else "I"
    label = tag + str([0, 1018, 509, 255, 127][dom])
    wind = []
    for day in [2, 3]:
        if relaxed and day not in relaxed:
            continue
        src = Path(f"{tag}{day}/map{dom}.npz")
        assert src.with_suffix(".ready").exists()
        d = dict(np.load(src))
        np.testing.assert_array_equal(d["hours"], HOURS[9*(day-2):9*(day-1)])
        if not wind:
            tr = Transformer.from_crs(4326, crs, always_xy=True)
            x, y = tr.transform(d["vlon"], d["vlat"])
            tri = Triangulation(x, y, d["tri"])
            # Check coverage, including the extreme corners.
            cover = tri.get_trifinder()(*np.meshgrid(*([np.linspace(-16000, 16000, 321)]*2)))
            assert cover.min() >= 0
            use = np.flatnonzero((abs(x[tri.triangles]) <= 16500).any(1) &
                                 (abs(y[tri.triangles]) <= 16500).any(1))
            vi, ix = np.unique(tri.triangles[use], return_inverse=True)
            vertices = np.column_stack((x[vi], y[vi]))
            ref = d
        for k in ["tri", "cells", "vlon", "vlat", "uuid"]:
            np.testing.assert_array_equal(d[k], ref[k])
        if dom > 1:
            subset = cores / "icon" / (("relax" if relaxed else "") + f"may{day}_d0{dom}.npz")
            with np.load(subset) as sample:
                idx = np.searchsorted(d["cells"], sample["cells"])
                np.testing.assert_array_equal(d["cells"][idx], sample["cells"])
                s = np.hypot(sample["u10"], sample["v10"])
                for i in range(9):
                    a = s[12*i:12*i+13]
                    np.testing.assert_allclose(d["speed"][i, idx], (.5*(a[0]+a[-1])+a[1:-1].sum(0))/12, atol=1e-9)
        wind.append(d["speed"][:, use])
    return label, dict(size=len(use), vertices=encode(vertices, "<f4"), triangles=encode(ix, "<u4"),
                       data=[pack(np.concatenate(wind))])


def comparison_figures(folder, paired=False, web=False):
    if folder is None:
        return ""
    parts = []
    charts = [("reversals", "Lidar · Two possible lee reversals"),
              ("lidar", "Lidar · Mean profiles at two heights"),
              ("speed", "Hourly speed · Ridge and Weissfluhjoch station")]
    if (folder / "gaudergrat-scans.png").is_file():
        charts.insert(1, ("scans", "Lidar · Slowdown and error for each scan"))
    if paired:
        charts = [("terrain", "Wind patterns · Valley and ridge speeds on common ground"),
                  ("response", "TPI experiment · Valley response and station errors")]
    if web:
        charts = [(key, label) for key, label in charts if key == "terrain"]
    for name, title in charts:
        data = (folder / f"gaudergrat-{name}.png").read_bytes()
        src = "data:image/png;base64," + base64.b64encode(data).decode()
        parts.append(f'<details class="chart" id="{name}"><summary>{title}</summary>'
                     f'<p>Both cases with fixed settings. The map controls do not change this figure.</p>'
                     f'<img loading="lazy" src="{src}" alt="{title}"></details>')
    return "".join(parts)


def web_assets(folder, grids):
    """Keep meshes and small fields together. Load fine variants individually."""
    folder.mkdir(exist_ok=True, parents=True)
    shared = bytearray()
    offsets = {}

    def save(raw):
        name = "gg-" + hashlib.sha256(raw).hexdigest()[:16] + ".bin"
        path = folder / name
        tmp = path.with_suffix(".part")
        tmp.write_bytes(raw)
        assert tmp.read_bytes() == raw
        os.replace(tmp, path)
        return name

    def ref(encoded, separate=False):
        raw = base64.b64decode(encoded, validate=True)
        if separate:
            return dict(url=save(raw))
        key = hashlib.sha256(raw).digest()
        if key not in offsets:
            start = len(shared)
            shared.extend(raw)
            offsets[key] = [start, len(shared)]
        return dict(span=offsets[key])

    for key, grid in grids.items():
        for field in ("vertices", "triangles"):
            if field in grid:
                grid[field] = ref(grid[field])
        if key[0] in "HM":
            size, rem = divmod(len(zlib.decompress(base64.b64decode(grid["data"][0]))), 18 * 2)
            assert not rem and size % grid["nx"] == 0
            grid["size"] = size
        grid["data"] = [ref(v, key in ("H100", "M100", "H50", "M50")) for v in grid["data"]]
    return save(shared)


def build(out, cores, relaxed, partial, figures=None, tpi=None, web=False):
    assert relaxed in ([], [2], [2, 3])
    grids = {}
    for dx in [250, 100, 50, 500, 1000]:
        crs, regulars = regular(dx, cores, partial)
        if dx == 250:
            projection = crs
            _, coef, marks = geometry(crs)
        assert crs == projection
        if tpi and dx != 50:
            with np.load(f"speed-{dx}.npz") as base:
                series = regulars[f"H{dx}"]["data"]
                for mode in ("on", "off"):
                    with np.load(tpi / "pair" / mode / f"speed-{dx}.npz") as d:
                        for key in ("hours", "axis", "topo"):
                            np.testing.assert_array_equal(base[key], d[key])
                        assert d["mode"] == mode and d["speed"].shape == base["speed"].shape
                        if mode == "on":
                            diff = np.abs(base["speed"] - d["speed"])
                            print(dx, "control vs original, mean/max", diff.mean(), diff.max())
                            if dx != 100:
                                np.testing.assert_allclose(diff, 0, atol=2e-6)
                        series.append(pack(d["speed"]))
        grids.update(regulars)
        print(dx, "regular grids checked", flush=True)
    for mode, count in [([], 3)] + ([(relaxed, 4)] if relaxed else []):
        for dom in range(1, count+1):
            key, data = icon(dom, crs, mode, cores)
            grids[key] = data
            print(key, data["size"], flush=True)
    colors = {k: np.rint(c(np.linspace(0, 1, 256))[:, :3]*255).astype(int).tolist()
              for k, c in [("Alpine", PALETTE), ("Viridis", plt.get_cmap("viridis")),
                           ("Inferno", plt.get_cmap("inferno")), ("Cividis", plt.get_cmap("cividis")), ("Turbo", plt.get_cmap("turbo"))]}
    payload = dict(grids=grids, marks=marks, coef=coef, colors=colors, relaxed=relaxed, paired=bool(tpi))
    template = Path(__file__).with_name("window_maps.html").read_text()
    assert template.count("__DATA__") == 1
    if web:
        assert not partial and relaxed == [2, 3] and tpi
        payload["bundle"] = web_assets(out.parent, grids)
        template = template.replace("<!--ATLAS-->", '<a href="index.html">← Swiss wind atlas · 2020</a>')
    template = template.replace("<!--FIGURES-->", comparison_figures(tpi, True, web) + comparison_figures(figures, web=web))
    html = template.replace("__DATA__", json.dumps(payload, separators=(",", ":"), allow_nan=False))
    out.parent.mkdir(exist_ok=True, parents=True)
    tmp = out.with_suffix(".tmp.html")
    tmp.write_text(html)
    assert tmp.stat().st_size == len(html.encode())
    os.replace(tmp, out)
    print(out, out.stat().st_size)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--cores", type=Path, default=Path(".."))
    p.add_argument("--relaxed", nargs="*", type=int, default=[])
    p.add_argument("--figures", type=Path, help="embed the paired comparison figures")
    p.add_argument("--tpi", type=Path, help="paired HICAR runs and terrain figures")
    p.add_argument("--partial", action="store_true", help="allow missing MLWind while computing")
    p.add_argument("--web", action="store_true", help="publish model maps with external assets and atlas link")
    build(**vars(p.parse_args()))
