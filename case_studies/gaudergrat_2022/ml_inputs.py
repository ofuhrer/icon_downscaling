"""Cut out predictors, station context and delivered WmeanH for 2–3 May."""
from datetime import datetime
import ctypes as ct
import json
import os
from pathlib import Path

import netCDF4 as nc
import numpy as np

from extract import B, G, M, YEAR, chunk, hours, publish

# Feature order from the frozen WmeanH model, checked again before inference.
features = """
NWP_ASHFL_S
NWP_ASOB_S
NWP_CAPE_ML
NWP_CAPE_MU
NWP_CIN_ML
NWP_CIN_MU
NWP_DURSUN
NWP_SX_500M_10M
NWP_T_ml71
NWP_T_ml80
NWP_T_pl700
NWP_T_pl850
NWP_U_10M
NWP_U_10M_AV
NWP_U_ml71
NWP_U_ml80
NWP_U_pl700
NWP_U_pl850
NWP_V_10M
NWP_V_10M_AV
NWP_V_ml71
NWP_V_ml80
NWP_V_pl700
NWP_V_pl850
NWP_WSPEED_10M
NWP_WSPEED_10M_AV
NWP_WSPEED_m1h_10M_AV
NWP_WSPEED_ml71
NWP_WSPEED_ml80
NWP_WSPEED_p1h_10M_AV
NWP_WSPEED_pl700
NWP_WSPEED_pl850
NWP_W_ml71
NWP_W_ml80
NWP_Z0
TIME_cos_hourofday
TIME_sin_hourofday
TOPO_DEM
TOPO_EASTING
TOPO_NORTHING
TOPO_SN_DERIVATIVE_2000M_SIGRATIO1
TOPO_TPI_2000M
TOPO_TPI_500M
TOPO_WE_DERIVATIVE_2000M_SIGRATIO1
TOPO_model_elevation_difference
WRI_AR
WRI_AT
WRI_EuBL
WRI_GL
WRI_ScBL
WRI_ScTr
WRI_ZO
""".split()
t0 = int((datetime(2022, 5, 2) - YEAR).total_seconds() / 3600)
t = t0 + np.arange(48)


def meta(p, k):
    return json.loads((p / k / "zarr.json").read_text())


def rows(p):
    times = chunk(p, "time", 3)
    r = np.searchsorted(times, t)
    assert np.array_equal(times[r], t)
    return r + 3 * len(times)


def stations():
    x = G.parent / "x.zarr"
    y = G.parent / "y.zarr"
    ids = chunk(x, "station")
    assert np.array_equal(ids, chunk(y, "station"))
    r = rows(x)
    assert np.array_equal(r, rows(y))
    assert (r // 39119 == 2).all()
    obs = chunk(y, "WmeanH", 0, 2)[:, r % 39119].T
    data = {}
    for k in features:
        dims = meta(x, k)["dimension_names"]
        if dims == ["time", "station"]:
            a = chunk(x, k, 2)[r % 39119]
        elif dims == ["station"]:
            a = chunk(x, k)[None, :]
        else:
            assert dims == ["time"]
            a = chunk(x, k)[r, None]
        assert np.isfinite(a).all(), k
        data[k] = a
    for name in ["x", "y", "station_elevation", "height_above_ground", "height_on_roof"]:
        data[name] = chunk(y, name)
    near = np.hypot(data["x"] - 2779824, data["y"] - 1192219) < 15000
    print("context", len(ids), "near", ids[near], np.isfinite(obs[:, near]).sum(axis=0))
    train = chunk(B / "stations/x_train.zarr", "station")
    publish("context", ids=ids, t=t, obs=obs, train=np.isin(ids, train), **data)


def subset(coord, centre, radius):
    i = np.flatnonzero(abs(coord - centre) < radius)
    assert len(i) > 1 and np.all(np.diff(i) == 1)
    return slice(i[0], i[-1] + 1)


def grid(radius=16000):
    x, y = chunk(G, "x"), chunk(G, "y")
    i, j = subset(x, 2779824, radius), subset(y, 1192219, radius)
    with nc.Dataset(next(M.glob("WmeanH*20220501*.nc"))) as f:
        assert np.array_equal(f["E"][:], x) and np.array_equal(f["N"][:], y)
        assert np.array_equal(hours(f["time"][24:72], f["time"].units), t)
        delivered = f["WmeanH"][24:72, j, i].filled(np.nan)
        print("delivered", delivered.shape, np.nanmean(delivered), f["WmeanH"].units)
    r = rows(G)
    assert r[0] % 24 == 0
    data = {}
    for k in features + ["NWP_HSURF", "NWP_WDIR_10M"]:
        dims = meta(G, k)["dimension_names"]
        if dims == ["y", "x"]:
            a = chunk(G, k)[j, i].copy()
        else:
            assert dims in (["time"], ["time", "y", "x"])
            sel = np.s_[:] if len(dims) == 1 else np.s_[:, j, i]
            a = np.concatenate([chunk(G, k, n)[sel].copy() for n in r[::24] // 24])
        data[k] = a
        print(k, a.shape, np.isnan(a).sum())
    publish("grid", x=x[i], y=y[j], t=t, delivered=delivered, **data)


def terrain(radius=16500):
    p = B / "raw/topo/topo.zarr"

    def coord(k):
        d = meta(p, k)
        assert d["codecs"][-1]["name"] == "zstd"
        buf = ct.create_string_buffer(200000)
        b = (p / k / "c/0").read_bytes()
        lib = ct.CDLL(str(Path(os.environ["BLOSC"]).parent / "libzstd.so"))
        n = lib.ZSTD_decompress(buf, len(buf), b, len(b))
        a = np.frombuffer(buf.raw[:n], dtype=d["data_type"])
        assert list(a.shape) == d["shape"]
        return a

    x, y = coord("x"), coord("y")
    assert np.array_equal(coord("azimuth"), np.arange(0, 360, 5))
    i, j = subset(x, 2779824, radius), subset(y, 1192219, radius)
    assert i.start // 4096 == (i.stop - 1) // 4096 == 2
    assert j.start // 4096 == (j.stop - 1) // 4096 == 1
    ii = slice(i.start % 4096, i.stop % 4096)
    jj = slice(j.start % 4096, j.stop % 4096)
    data = {}
    for k in ("dem", "TPI_500M", "TPI_2000M", "WE_DERIVATIVE_2000M_SIGRATIO1",
              "SN_DERIVATIVE_2000M_SIGRATIO1"):
        data["TOPO_" + k.upper()] = chunk(p, k, 1, 2)[jj, ii].copy()
        assert data["TOPO_" + k.upper()].shape == (len(y[j]), len(x[i]))
    sx = np.concatenate([chunk(p, "SX_RADIUS500", n, 1, 2)[:, jj, ii].copy()
                         for n in range(36)])
    print("raw SX", sx.shape)
    publish("terrain", x=x[i], y=y[j], sx=sx, **data)


if __name__ == "__main__":
    stations()
    grid()
    terrain()
