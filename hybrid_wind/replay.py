"""Reconstruct native hourly fields for a small LV95 region and selected sites."""

from pathlib import Path
import json
import os
import sys

import numpy as np


def save(path, **data):
    temp = path.with_suffix(".partial.npz")
    with temp.open("xb") as f:
        np.savez(f, **data)
    with np.load(temp) as check:
        for k, v in data.items():
            np.testing.assert_array_equal(check[k], v)
    os.replace(temp, path)
    path.with_suffix(".npz.ready").touch()


def points(folder, national=False):
    import pandas as pd

    src = folder / "hybrid"
    m = pd.read_csv(src / "installations.csv")
    with (
        np.load(folder / "sek2020/annual-context.npz") as s,
        np.load(folder / "gg22/context.npz") as ctx,
    ):
        m = m[
            m.nat_abbr.isin(s["context"])
            & m.smn
            & (m.since_date < "2005-01-01")
            & (m.till_date.fillna("2099") > "2005-01-01")
            & m.height_ag.between(6, 15)
        ].copy()
        idx = [list(ctx["ids"]).index(name) for name in m.nat_abbr]
        m = m[np.hypot(ctx["x"][idx] - m.e_coord, ctx["y"][idx] - m.n_coord) < 50]
        y = pd.read_csv(next(src.glob("smn_corrected*010h0*.csv")), nrows=3)
        m = m[m.nat_abbr.isin(y.iloc[1:, 3:].dropna(axis=1).columns)]
        if not m.nat_abbr.is_unique or set(m.nat_abbr) & set(s["ids"]):
            raise ValueError("ambiguous stations or holdout leakage")
        ids = m.nat_abbr.to_numpy(dtype=str)
        if national:
            idx = [list(ctx["ids"]).index(name) for name in ids]
            x, y = np.meshgrid(np.arange(2474500, 2844000, 1000), np.arange(1059500, 1324000, 1000))
            # Use the GP station coordinates for both dates. The dated
            # installation positions above are a location stability filter.
            save(
                Path("points.npz"),
                ids=ids,
                e=np.r_[ctx["x"][idx], x.ravel()],
                n=np.r_[ctx["y"][idx], y.ravel()],
            )
            return
    with np.load(folder / "gg22/snapshots/grid.npz") as g:
        x, y = np.meshgrid(g["x"], g["y"])
    e, n = (np.floor(a.ravel() / 1000) * 1000 + 500 for a in (x, y))
    print("points", len(ids), len(e))
    save(
        Path("points.npz"),
        ids=ids,
        e=np.r_[m.e_coord.to_numpy(), e],
        n=np.r_[m.n_coord.to_numpy(), n],
    )


def weights(path):
    import netCDF4 as nc
    from scipy.spatial import Delaunay, cKDTree
    from pyproj import Transformer

    with nc.Dataset(os.environ["ICON_EXTPAR"]) as f:
        lon, lat = [np.rad2deg(np.asarray(f[k][:]).ravel()) for k in ("clon", "clat")]
    if len(lon) != 1147980:
        raise ValueError("wrong native grid")
    with np.load(path) as points:
        p = np.column_stack(
            Transformer.from_crs(2056, 32632, always_xy=True).transform(points["e"], points["n"])
        )
        ids = points["ids"]
    ico = np.column_stack(Transformer.from_crs(4326, 32632, always_xy=True).transform(lon, lat))
    nearest = np.unique(cKDTree(ico).query(p, k=12)[1])
    tri = Delaunay(ico[nearest])
    j = tri.find_simplex(p)
    if j.min() < 0:
        raise ValueError("outside donor mesh")
    a = tri.transform[j]
    w = np.einsum("nij,nj->ni", a[:, :2], p - a[:, 2])
    w = np.column_stack([w, 1 - w.sum(axis=1)])
    ix = nearest[tri.simplices[j]]
    if np.linalg.norm(ico[ix] - p[:, None, :], axis=-1).max() > 3000 or w.min() < -1e-8:
        raise ValueError("interpolation failed")
    save(Path("weights.npz"), ids=ids, ix=ix, w=w)


def read_messages(path, ix, w, *, averages_only=False):
    import eccodes as ec
    import hashlib

    meta = json.loads((path / "input.json").read_text())
    fields = {}
    day = str(meta["averages"]["messages"][0]["dataDate"])
    for tag, data in meta.items():
        if averages_only and tag != "averages":
            continue
        with (path / (tag + ".grib")).open("rb") as f:
            sha = hashlib.sha256()
            for block in iter(lambda: f.read(2**20), b""):
                sha.update(block)
            if sha.hexdigest() != data["sha256"]:
                raise ValueError("source checksum")
            f.seek(0)
            for m in data["messages"]:
                g = ec.codes_grib_new_from_file(f)
                try:
                    if (
                        ec.codes_get(g, "numberOfMissing")
                        or ec.codes_get(g, "numberOfPoints") != 1147980
                    ):
                        raise ValueError(m)
                    v = (ec.codes_get_values(g)[ix] * w).sum(axis=1)
                finally:
                    ec.codes_release(g)
                name = m["shortName"]
                if tag in ("model", "pressure"):
                    name += ("_ml" if tag == "model" else "_pl") + str(m["level"])
                t = m["validityTime"]
                end = int(m["validityDate"]) != int(day)
                minute = 1440 * int(end) + 60 * (t // 100) + t % 100
                fields.setdefault("NWP_" + name, {})[minute] = v
    return day, fields


def extract(path):
    with np.load("weights.npz") as a:
        ids, ix, w = a["ids"], a["ix"], a["w"]
    day, fields = read_messages(path, ix, w)
    out = {}
    for name, d in fields.items():
        v = np.array([d[i] for i in sorted(d)])
        if name.endswith("_AV"):
            np.testing.assert_array_equal(sorted(d), np.arange(10, 181, 10))
            v = v.reshape(3, 6, -1).mean(axis=1)
        else:
            np.testing.assert_array_equal(sorted(d), [60, 120])
        if not np.isfinite(v).all():
            raise ValueError(name)
        out[name] = v.astype("f4")
    p = Path("/scratch/mch/illornsj/mlwind/2_operational_input/external/wri/WRI_projections.txt")
    with p.open() as f:
        (row,) = [line.split() for line in f if day + "_00" in line]
    for k, v in zip("AT ZO ScTr AR EuBL ScBL GL".split(), row[2:]):
        out["WRI_" + k] = np.float32(v)
    print(day, len(ids), sorted(out), flush=True)
    save(Path(day + ".npz"), ids=ids, **out)


if __name__ == "__main__":
    {
        "national": lambda folder: points(folder, True),
        "points": points,
        "weights": weights,
        "extract": extract,
    }[sys.argv[1]](Path(sys.argv[2]))
