"""Read the 2020 archives in parallel by calendar month. All times are ending UTC."""

import ctypes as ct
import struct
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
import sys
import numpy as np
import netCDF4 as nc

H = Path(os.environ["HC"])
B = Path(os.environ["SEK_INPUT"])
M = Path(os.environ["SEK_GRID"])
D = Path(os.environ["RESULTS"])
Y = B / "stations/y_test_target.zarr"
G = B / "full_grid/switzerland/x_grid.zarr"
YEAR = datetime(2020, 1, 1)
SPEED = "wind_speed_10m_mean_1h"
WMAX = "wind_speed_10m_10min_max_1h"
REA = "NWP_WSPEED_10M_AV"


# The pinned environment has libblosc but no Zarr 3 python package.
def chunk(root, key, *idx):
    p = root / key
    meta = json.loads((p / "zarr.json").read_text())
    shape = meta["chunk_grid"]["configuration"]["chunk_shape"]
    assert meta["zarr_format"] == 3 and meta["codecs"][-1]["name"] == "blosc"
    file = (p / "c").joinpath(*(str(i) for i in (*idx, *([0] * (len(shape) - len(idx))))))
    enc = file.read_bytes()
    size = struct.unpack_from("<I", enc, 4)[0]
    # The national directional terrain table uses one 452 MB float32 chunk.
    if key == "SX_RADIUS500" and shape == [72, 1060, 1480]:
        assert meta["data_type"] == "float32" and size == 72 * 1060 * 1480 * 4
    else:
        assert 0 < size < 350000000
    buf = ct.create_string_buffer(size)
    lib = ct.CDLL(os.environ["BLOSC"])
    rc = lib.blosc_decompress_ctx(enc, buf, ct.c_size_t(size), 1)
    if rc != size:
        raise ValueError(file)
    if meta["data_type"] == "string":
        b = buf.raw
        i = 4
        values = []
        for _ in range(meta["shape"][0]):
            n = struct.unpack_from("<I", b, i)[0]
            i += 4
            values.append(b[i : i + n].decode())
            i += n
        return np.array(values)
    assert meta["codecs"][0]["name"] == "bytes" and (
        np.dtype(meta["data_type"]).itemsize == 1
        or meta["codecs"][0]["configuration"]["endian"] == "little"
    )
    arr = np.frombuffer(buf, dtype=meta["data_type"]).reshape(shape)
    if key == "time":
        return hours(arr, meta["attributes"]["units"])
    return arr


def hours(a, unit):
    # Avoid converting padding through Python dates.
    return np.rint(
        (a - nc.date2num(YEAR, unit)) * {"hours": 1, "days": 24}[unit.split()[0]]
    ).astype(int)


def publish(name, **data):
    p = D / (name + ".npz")
    tmp = D / (name + f".{os.getpid()}.partial")
    with tmp.open("wb") as f:
        np.savez(f, **data)
    with np.load(tmp) as f:
        assert set(f.files) == set(data)
        for k, v in data.items():
            assert f[k].shape == np.shape(v)
    os.replace(tmp, p)
    p.with_suffix(".ready").touch()


def hfile(month, j):
    paths = list((H / "wind" / month).glob(f"{j:03}_*/attempt-*/archive.ready"))
    assert len(paths) == 1, (month, j, paths)
    d = paths[0].parent
    r = json.loads((d / "archive.json").read_text())
    assert r["status"] == "validated" and len(r["files"]) == 1
    return d / next(iter(r["files"]))


def geometry():
    import shapely
    from shapely.ops import transform
    from scipy.spatial import cKDTree
    from pyproj import Transformer

    proj = Transformer.from_crs(4326, 2056, always_xy=True).transform
    geo = json.loads(Path(os.environ["BOUNDARY"]).read_text())
    polygon = transform(
        proj,
        shapely.union_all(
            [shapely.make_valid(shapely.geometry.shape(f["geometry"])) for f in geo["features"]]
        ),
    )
    assert 4e10 < polygon.area < 4.3e10
    shapely.prepare(polygon)
    e, n = chunk(G, "x"), chunk(G, "y")
    print("REA grid", e[:3], n[:3], flush=True)
    assert np.array_equal(e, np.arange(2474125, 2844000, 250))
    assert np.array_equal(np.sort(n), np.arange(1059125, 1324000, 250))
    x, y = np.meshgrid(e[::4] + 375, np.sort(n)[::4] + 375)
    ch = shapely.intersects_xy(polygon, x, y)
    with nc.Dataset(hfile("2020-01", 4)) as f:
        lat, lon = f["lat"][:].squeeze().data, f["lon"][:].squeeze().data
        mask = f["archive_mask"][:].filled(0).astype(bool)
    print("mask", mask.sum(), lat.shape, flush=True)
    assert mask.sum() == 1223535
    with nc.Dataset(os.environ["STATIC"]) as f:
        assert np.allclose(lat, f["lat"][:].squeeze(), atol=0.00005)
        fields = {
            k: f[k][:].squeeze().data
            for k in [
                "topo",
                "landmask",
                "landuse_category",
                "glacier_fraction",
                "slope_rad",
                "aspect_rad",
                "topo_driving",
            ]
        }
    a, b = proj(lon, lat)
    bins = ((b - 1059000) // 1000).astype(int) * 370 + ((a - 2474000) // 1000).astype(int)
    mask &= (a >= 2474000) & (a < 2844000) & (b >= 1059000) & (b < 1324000)
    count = np.bincount(bins[mask], minlength=x.size)
    assert count[ch.ravel()].min() >= 20
    sites = chunk(Y, "station")
    sx, sy = proj(chunk(Y, "lon"), chunk(Y, "lat"))
    alt = chunk(Y, "station_elevation")
    ind = np.flatnonzero(mask)
    tree = cKDTree(np.column_stack((a.ravel()[ind], b.ravel()[ind])))
    dist, idx = tree.query(np.column_stack((sx, sy)), k=81)
    pos = ind[idx]
    elev = fields["topo"].ravel()[pos]
    land = fields["landmask"].ravel()[pos] > 0.5

    def select(cost):
        return pos[np.arange(len(pos)), np.argmin(cost, axis=1)]

    near = pos[:, 0]
    landcell = select(dist + 1e5 * (~land))
    similar = select(
        np.where((dist <= 1000) & land, dist + 5 * abs(elev - alt[:, None]), 1e6 + dist)
    )
    loc = np.stack([near, landcell, similar])
    separation = np.hypot(a.ravel()[loc] - sx, b.ravel()[loc] - sy)
    interior = shapely.intersects_xy(polygon, a, b) & mask
    print(
        "Swiss coverage", ch.sum(), interior.sum(), "station distance", dist[:, 0].min(), flush=True
    )
    xx, yy = np.meshgrid(e, np.sort(n))
    swiss = shapely.intersects_xy(polygon, xx, yy)
    dd, ii = tree.query(np.column_stack([xx[swiss], yy[swiss]]))
    match = ind[ii]
    assert dd.max() < 155
    dem = chunk(G, "TOPO_DEM")
    publish(
        "grid",
        swiss=swiss,
        match=match,
        dem=dem if n[0] < n[-1] else dem[::-1],
        a=a.astype("f4"),
        b=b.astype("f4"),
        x=x,
        y=y,
        ch=ch,
        e=e,
        n=n,
        lat=lat,
        lon=lon,
        bins=bins[mask],
        count=count,
        mask=mask,
        interior=interior,
        sites=sites,
        loc=loc,
        dist=separation,
        alt=alt,
        sx=sx,
        sy=sy,
        **fields,
    )


def blockmean(z):
    r = z.reshape(len(z), 265, 4, 370, 4)
    return r.mean(axis=(2, 4), dtype=np.float32)


def process(key, month, test=False):
    start = datetime(2020, month, 1)
    end = start + timedelta(days=1) if test else datetime(2020 + month // 12, month % 12 + 1, 1)
    first = (start - YEAR).days * 24 + 1
    last = (end - YEAR).days * 24
    want = np.arange(first, last + 1)
    geo = np.load(D / "grid.npz")
    ch = geo["ch"]
    series = np.empty((len(want), ch.sum()), np.float32)
    native_shape = (1431, 2061) if key == "H" else (1060, 1480)
    total = np.zeros(native_shape, np.float64)
    peak = np.full(native_shape, -np.inf, np.float32)
    extra = {}
    name = ("pilot" if test else "") + f"{key}{month:02}"
    swiss = geo["interior" if key == "H" else "swiss"]
    # Contiguous columns per tile for the annual and seasonal order statistics.
    values = np.empty((len(want), swiss.sum()), np.float32)
    if key == "H":
        loc = geo["loc"]
        mask = geo["mask"]
        bins = geo["bins"]
        count = geo["count"]
        station = np.empty((len(want), *loc.shape), np.float32)
        peak10 = peak.copy()
        peakhr = np.zeros(native_shape, np.int16)
        high = np.zeros(native_shape, np.int16)
        tops = []
        flags = []
        for j in range(len(want) // 12):
            path = hfile(start.strftime("%Y-%m"), 4 + j)
            rep = json.loads(path.with_name("segment.json").read_text())
            assert rep["hicar_commit"].startswith("0294a983")
            with nc.Dataset(path) as f:
                t = hours(f["time"][:], f["time"].units)
                assert np.array_equal(t, want[j * 12 : j * 12 + 12])
                flags.append(
                    [
                        t[0],
                        int(f.getncattr("wind.wind_iterations")),
                        len(rep.get("validation_warnings", [])),
                    ]
                )
                for k in [SPEED, WMAX]:
                    f[k].set_auto_maskandscale(False)
                    assert np.isclose(f[k].scale_factor, 0.01) and f[k].add_offset == 0
                w = f[SPEED][:].astype(np.float32) * 0.01
                mx = f[WMAX][:].astype(np.float32) * 0.01
                assert np.all(w[:, mask] >= 0) and np.all(mx[:, mask] >= 0)
                values[j * 12 : j * 12 + 12] = w[:, swiss]
                total += w.sum(axis=0, dtype=np.float64)
                high += (w > 60).sum(axis=0, dtype=np.int16)
                for i, hr in enumerate(t):
                    speed = w[i]
                    slot = hr - first
                    peakhr[speed > peak] = hr
                    np.maximum(speed, peak, out=peak)
                    np.maximum(mx[i], peak10, out=peak10)
                    station[slot] = speed.ravel()[loc]
                    aggregated = np.bincount(bins, weights=speed[mask], minlength=count.size)
                    series[slot] = aggregated[ch.ravel()] / count[ch.ravel()]
                    p = speed.argmax()
                    tops.append(
                        (
                            hr,
                            p,
                            speed.flat[p],
                            mx[i].max(),
                            int((speed > 60).sum()),
                            int((mx[i] > 60).sum()),
                        )
                    )
            if j % 10 == 0:
                print(key, month, j, flush=True)
        for v in [peak, peak10, total]:
            v[~mask] = np.nan
        extra = dict(
            station=station, peak10=peak10, peakhr=peakhr, high=high, tops=tops, flags=flags
        )
    else:
        if key == "R":
            t = chunk(G, "time", 2)
            assert t[87648 - 2 * len(t)] == 0 and t[87648 + 8784 - 2 * len(t)] == 8784

        def add(offset, z):
            assert np.isfinite(z).all() and z.min() >= 0, (offset, np.nanmin(z), np.isnan(z).sum())
            series[offset : offset + len(z)] = blockmean(z)[:, ch]
            values[offset : offset + len(z)] = z[:, swiss]
            total[:] += z.sum(axis=0, dtype=np.float64)
            np.maximum(peak, z.max(axis=0), out=peak)

        pos = 0
        while pos < len(want):
            hr = first + pos
            if key == "R":
                i, k = divmod(hr + 87648, 24)
                raw = chunk(G, REA, i)
                if geo["n"][0] > geo["n"][-1]:
                    raw = raw[:, ::-1, :]
                z = raw[k : k + len(want) - pos]
                add(pos, z)
                pos += len(z)
            else:
                dt = YEAR + timedelta(hours=hr)
                p = next(M.glob(f"WmeanH_ch01r.swiss.lv95_{dt:%Y%m}*.nc"))
                with nc.Dataset(p) as f:
                    assert np.array_equal(f["E"][:], geo["e"]) and np.array_equal(
                        np.sort(f["N"][:]), np.sort(geo["n"])
                    )
                    t = hours(f["time"][:], f["time"].units)
                    k = int(np.flatnonzero(t == hr)[0])
                    while k < len(t) and pos < len(want):
                        stop = min(k + 107, len(t), k + len(want) - pos)
                        assert np.array_equal(t[k:stop], want[pos : pos + stop - k])
                        z = f["WmeanH"][k:stop].filled(np.nan)
                        if f["N"][0] > f["N"][-1]:
                            z = z[:, ::-1]
                        add(pos, z)
                        pos += len(z)
                        k = stop
            print(key, month, pos, flush=True)
    assert np.isfinite(series).all() and series.min() >= 0
    for i, block in enumerate(np.array_split(values, 24, axis=1)):
        p = D / f"{name}-{i:02}.npy"
        tmp = p.with_suffix(".partial")
        with tmp.open("wb") as f:
            np.save(f, np.ascontiguousarray(block.T))
        assert np.load(tmp, mmap_mode="r").shape == block.T.shape
        os.replace(tmp, p)
    print("done", key, month, len(want), series.mean(), series.max(), flush=True)
    publish(
        ("pilot" if test else "") + f"{key}{month:02}",
        t=want,
        series=series,
        mean=(total / len(want)).astype("f4"),
        peak=peak,
        **extra,
    )


if __name__ == "__main__":
    print(nc.__version__, np.__version__, os.environ.get("SLURM_JOB_ID"), flush=True)
    if sys.argv[1] == "geometry":
        geometry()
    else:
        process(sys.argv[1], int(sys.argv[2]), "test" in sys.argv)
