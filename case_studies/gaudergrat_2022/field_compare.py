"""Paired hourly wind fields on common ground. Run from the case folder."""

import argparse
from pathlib import Path
from itertools import combinations

import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy.signal import fftconvolve
from scipy.sparse import csr_matrix
import shapely as sh

from valley_report import corridor, hour, speed

HOURS = np.r_[13:22, 33:42]
AXIS = np.arange(-7875, 8000, 250)
CRS = "+proj=aeqd +lat_0=46.856781515 +lon_0=9.797038053 +datum=WGS84 +units=m"
FROM_LV = Transformer.from_crs(2056, CRS, always_xy=True)
FROM_GEO = Transformer.from_crs(4326, CRS, always_xy=True)
LEVELS = ((1018, 1000), (509, 500), (255, 250), (127, 100))


def square(axis):
    x, y = np.meshgrid(axis, axis)
    return x.ravel(), y.ravel()


def box(x, y, dx):
    return sh.box(x - dx / 2, y - dx / 2, x + dx / 2, y + dx / 2)


def overlap(source, target):
    # Polygon intersection in the local plane. No raster interpolation.
    row, col = sh.STRtree(source).query(target)
    areas = sh.area(sh.intersection(target[row], source[col]))
    weights = csr_matrix(
        (areas / sh.area(target)[row], (row, col)), shape=(len(target), len(source))
    )
    np.testing.assert_allclose(weights.sum(axis=1), 1.0, atol=3e-7, rtol=0)
    return weights


def tpi(z, dx=50):
    x = np.arange(-4000, 4001, dx)
    d2 = x[:, None] ** 2 + x**2
    k = ((d2 > 0) & (d2 <= 4000**2)).astype(float)
    return z - fftconvolve(z, k / k.sum(), mode="same")


def prepare(root, out, extra=None):
    windows = root / "windows"
    x, y = square(AXIS)
    grid = box(x, y, 250)
    with np.load(root / "valley/native.npz") as native:
        mask = corridor(native).ravel()
        a, b = square(native["axis"])
        north = box(a[mask], b[mask], 200)
    targets = np.r_[grid, north]
    with np.load(root / "context.npz") as c:
        keep = np.isin(c["ids"], ["MMSAS", "DAV", "GRDAP", "WFJ", "ARO", "SRS"])
        ids = c["ids"][keep]
        px, py = FROM_LV.transform(c["x"][keep], c["y"][keep])
        sites = sh.points(px, py)
        obs = c["obs"][HOURS][:, keep]
        assert np.isfinite(obs).all() and len(ids) == 6
        np.testing.assert_array_equal(c["t"][HOURS], HOURS + 20448)
        meta = dict(
            ids=ids,
            px=px,
            py=py,
            obs=obs,
            mast=c["height_above_ground"][keep],
            train=c["train"][keep],
        )
    data = {}

    def add(polygons, arrays):
        matrix = overlap(polygons, targets)
        ii, jj = sh.STRtree(polygons).query(sites, predicate="intersects")
        np.testing.assert_array_equal(np.sort(ii), np.arange(len(ids)))
        for run, values in arrays.items():
            assert values.shape == (18, len(polygons)) and np.isfinite(values).all()
            means = (matrix @ values.T).T
            data[run] = means[:, : len(grid)].reshape(18, 64, 64)
            meta["north_" + run] = means[:, len(grid) :].mean(axis=1)
            meta["site_" + run] = values[:, jj[np.argsort(ii)]]
        print("Checked", list(arrays), len(polygons), flush=True)

    for dom, (di, dx) in enumerate(LEVELS, 1):
        for tag in ("R", "I") if dom <= 3 else ("R",):
            values = []
            for day in (2, 3):
                with np.load(windows / f"{tag}{day}/map{dom}.npz") as d:
                    sl = slice(0, 9) if day == 2 else slice(9, 18)
                    np.testing.assert_array_equal(d["hours"], HOURS[sl])
                    geom = [d[k] for k in ("uuid", "tri", "vlon", "vlat", "cells")]
                    if tag == "R" and day == 2:
                        base = geom
                    for a, b in zip(geom, base):
                        np.testing.assert_array_equal(a, b)
                    values.append(d["speed"])
            if tag == "R":
                p = np.column_stack(FROM_GEO.transform(base[2], base[3]))
                tri = sh.polygons(p[base[1]])
                sims = {}
            sims[tag + str(di)] = np.concatenate(values)
        add(tri, sims)

    for dx in [1000, 500, 250, 100, 50, 200]:
        with np.load(windows / f"speed-{dx}.npz") as h:
            np.testing.assert_array_equal(h["axis"], np.arange(-16000, 16001, dx))
            np.testing.assert_array_equal(h["hours"], HOURS)
            a, b = square(h["axis"])
            subset = (abs(a) <= 11200) & (abs(b) <= 14600)
            cells = box(a[subset], b[subset], dx)
            sims = {f"H{dx}": h["speed"].reshape(18, -1)[:, subset]}
            if dx == 50:
                meta["tpi"] = (overlap(cells, grid) @ tpi(h["topo"]).ravel()[subset]).reshape(
                    64, 64
                )
            if dx == 200:
                for job, label in [(6011637, "on"), (6011638, "off")]:
                    with np.load(root / f"valley/tpi/run-{job}.npz") as r:
                        assert str(r["mode"]) == "tpi-" + label
                        wind = hour(speed(r["surface"]), 12)[HOURS - 1]
                    if label == "on":
                        np.testing.assert_allclose(wind, h["speed"], atol=2e-6)
                    else:
                        sims["O200"] = wind.reshape(18, -1)[:, subset]
            if extra and dx in dict(LEVELS).values():
                for mode, tag in [("on", "C"), ("off", "O")]:
                    with np.load(extra / mode / f"speed-{dx}.npz") as d:
                        assert str(d["mode"]) == mode
                        for k in ["axis", "hours", "topo"]:
                            np.testing.assert_array_equal(d[k], h[k])
                        if mode == "on":
                            delta = np.abs(d["speed"] - h["speed"])
                            print(dx, "control vs original mean/max", delta.mean(), delta.max())
                            if dx != 100:
                                np.testing.assert_allclose(delta, 0, atol=2e-6)
                        sims[f"{tag}{dx}"] = d["speed"].reshape(18, -1)[:, subset]
            add(cells, sims)
        if dx == 200:
            continue
        with np.load(root / f"snapshots/mlwind-{dx}-windows.npz") as m:
            np.testing.assert_array_equal(m["t"], HOURS + 20448)
            assert set(ids) - set(m["ids"]) == {"SRS"}
            e, n = m["x"], m["y"]
            a, b = FROM_LV.transform(e, n)
            use = (abs(a) <= 11200) & (abs(b) <= 14600)
            corners = [
                np.column_stack(FROM_LV.transform(e[use] + u * dx / 2, n[use] + v * dx / 2))
                for u, v in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
            ]
            add(
                sh.polygons(np.stack(corners, axis=1)),
                {
                    f"M{dx}": m["delivered" if dx == 250 else "full"][:, use],
                    f"W{dx}": m["withheld"][:, use],
                },
            )
    np.savez_compressed(out / "paired.npz", **data, **meta, names=list(data))
    return data, meta


def corr(a, b):
    return np.corrcoef(a.ravel(), b.ravel())[0, 1]


def reduce(data, meta, out):
    spatial, paired, station, detail = [], [], [], []
    z = meta["tpi"]
    low, high = z <= -100, z >= 100
    print("Area by terrain position", low.sum() / 16, high.sum() / 16)
    for j, h in enumerate(HOURS):
        base = dict(day=2 + h // 24, end=h % 24)
        for name, a in data.items():
            f = a[j]
            change = np.concatenate([np.diff(f, axis=k).ravel() for k in (0, 1)])
            spatial.append(
                dict(
                    **base,
                    run=name,
                    mean=f.mean(),
                    sd=f.std(),
                    p10=np.percentile(f, 10),
                    p90=np.percentile(f, 90),
                    p99=np.percentile(f, 99),
                    low=f[low].mean(),
                    high=f[high].mean(),
                    terrain_corr=corr(f, z),
                    north=meta["north_" + name][j],
                    adjacent=np.abs(change).mean(),
                )
            )
            for k, site in enumerate(meta["ids"]):
                wind = meta["site_" + name][j, k]
                observation = meta["obs"][j, k]
                station.append(
                    dict(
                        **base,
                        run=name,
                        site=site,
                        mast=meta["mast"][k],
                        train=meta["train"][k],
                        measured=observation,
                        predicted=wind,
                        bias=wind - observation,
                        ae=abs(wind - observation),
                    )
                )
        for a, b in combinations(data, 2):
            p, q = data[a][j], data[b][j]
            p1, q1 = [v.reshape(16, 4, 16, 4).mean(axis=(1, 3)) for v in (p, q)]
            hp, hq = [
                v - np.repeat(np.repeat(w, 4, axis=0), 4, axis=1) for v, w in [(p, p1), (q, q1)]
            ]
            paired.append(
                dict(
                    **base,
                    run1=a,
                    run2=b,
                    diff=(q - p).mean(),
                    mad=np.abs(p - q).mean(),
                    spatial=corr(p, q),
                    km=corr(p1, q1),
                    subkm=corr(hp, hq),
                    overlap=np.logical_and(
                        p >= np.percentile(p, 90), q >= np.percentile(q, 90)
                    ).mean()
                    * 10,
                )
            )
    for group, sl in [(2, slice(None, 9)), (3, slice(9, None)), (0, slice(None))]:
        for name, a in data.items():
            p = a[sl]
            static = p.mean(axis=0)
            time = p.mean(axis=(1, 2))
            residual = p - static - time[:, None, None] + p.mean()
            total = p.var()
            pieces = np.array([static.var(), time.var(), residual.var()]) / total
            np.testing.assert_allclose(pieces.sum(), 1.0, atol=1.0e-6)
            detail.append(
                dict(
                    day=group,
                    run=name,
                    fixed=pieces[0],
                    common_time=pieces[1],
                    interaction=pieces[2],
                    typical_change=np.abs(np.diff(p, axis=0)).mean() if group else np.nan,
                )
            )
    for k, v in zip(
        ["fields", "pairs", "stations", "variance"], [spatial, paired, station, detail]
    ):
        pd.DataFrame(v).to_csv(out / (k + ".csv"), index=False)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--pair", type=Path)
    args = p.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    data, meta = prepare(args.root, args.out, args.pair)
    reduce(data, meta, args.out)
