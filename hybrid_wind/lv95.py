"""A diagnostic wind analysis on the exact Swiss statistical predictor grid."""

from pathlib import Path
import os
import sys
from time import monotonic

import netCDF4 as nc
import numpy as np
from pyproj import Transformer

from preprocessing.hicarprep.geometry import SleveConfig, build_sleve_geometry
from preprocessing.hicarprep.pipeline import read_coordinate, _remap_vertical_interfaces
from preprocessing.hicarprep.remap import build_rbf_weights, grid_fingerprint, RBFWeights
from .analysis import Domain
from .direct import remap_wind
from .produce import digest
from .replay import save


def lattice(source, area):
    x, y = source["x"], source["y"]
    np.testing.assert_array_equal(x, np.arange(2474125, 2844000, 250))
    np.testing.assert_array_equal(y, np.arange(1059125, 1324000, 250))
    cut = np.s_[:, :]
    if area == "cha":
        j, i = np.argmin(abs(y - 1220204)), np.argmin(abs(x - 2570912))
        cut = np.s_[j - 64 : j + 65, i - 64 : i + 65]
    elif area != "swiss":
        raise ValueError(area)
    return x[cut[1]], y[cut[0]], cut


def taper(x, y, width):
    if width <= 0 or min(np.ptp(x), np.ptp(y)) < 2 * width:
        raise ValueError("invalid blend width")
    edge = np.minimum(np.minimum(x - x[0], x[-1] - x), np.minimum(y - y[0], y[-1] - y)[:, None])
    return 0.5 - 0.5 * np.cos(np.pi * np.clip(edge / width, 0, 1))


def weights(source, area):
    start = monotonic()
    with np.load(source) as grid:
        x, y, cut = lattice(grid, area)
        e, n = np.meshgrid(x, y)
        np.testing.assert_array_equal(grid["TOPO_EASTING"][cut], e)
        np.testing.assert_array_equal(grid["TOPO_NORTHING"][cut], n)
    lon, lat = Transformer.from_crs(2056, 4326, always_xy=True).transform(e, n)
    ex, ny = Transformer.from_crs(4326, 2056, always_xy=True).transform(lon, lat)
    if np.hypot(ex - e, ny - n).max() > 0.1:
        raise ValueError("LV95 conversion")
    with nc.Dataset(os.environ["ICON_EXTPAR"]) as f:
        slat, slon = [read_coordinate(f, k) for k in ("clat", "clon")]
    op = build_rbf_weights(slat, slon, lat, lon)
    tmp = Path("weights.partial.nc")
    op.write(tmp)
    test = RBFWeights.read(tmp)
    if test.target_fingerprint != grid_fingerprint(lat, lon):
        raise ValueError("weights target")
    np.testing.assert_array_equal(op.donor_index, test.donor_index)
    np.testing.assert_allclose(op.weight, test.weight, atol=1e-12)
    tmp.rename("weights.nc")
    Path("weights.nc.ready").touch()
    print("weights", lat.shape, monotonic() - start)


def domain(source, area, op, bottom):
    with np.load(source) as g:
        x, y, cut = lattice(g, area)
        dem = g["TOPO_DEM"][cut]
    lon, lat = Transformer.from_crs(2056, 4326, always_xy=True).transform(*np.meshgrid(x, y))
    if op.target_fingerprint != grid_fingerprint(lat, lon):
        raise ValueError("mismatched target grid")
    support = taper(x, y, 8000 if area == "cha" else 10000)
    terrain = bottom + support * (dem - bottom)
    geom = build_sleve_geometry(terrain, SleveConfig(model_top_m=15000, smooth_window_radius=4))
    print(
        "elevation range", terrain.min(), terrain.max(), "minimum dz", geom["LAYER_THICKNESS"].min()
    )
    tmp = Path("domain.partial.nc")
    with nc.Dataset(tmp, "w") as f:
        f.epsg = 2056
        f.predictors_sha256 = digest(source)
        for k, v in [("x", x), ("y", y)]:
            f.createDimension(k, len(v))
            f.createVariable(k, "f8", (k,))[:] = v
        for k, v in [("lat", lat), ("lon", lon), ("support", support)]:
            f.createVariable(k, "f8", ("y", "x"))[:] = v
        for k, nz in [("HHL", 28), ("HFL", 27)]:
            f.createDimension("z" + k, nz)
            f.createVariable(k, "f8", ("z" + k, "y", "x"))[:] = geom[k][:nz]
    dom = Domain(tmp)
    np.testing.assert_allclose(
        dom.interfaces[0][support == 1], dem[support == 1], atol=1e-8, rtol=0
    )
    tmp.rename("domain.nc")
    Path("domain.nc.ready").touch()
    return dom, support, geom["HHL"][:28].copy(), geom["HFL"][:27].copy()


def run(source, area, withheld, backend="numba"):
    from dataclasses import replace

    start = monotonic()
    op = RBFWeights.read(Path("weights.nc"))
    donors = np.load("donors.npy")
    idx = np.searchsorted(donors, op.donor_index)
    np.testing.assert_array_equal(donors[idx], op.donor_index)
    op = replace(op, donor_index=idx)
    geom, _ = _remap_vertical_interfaces(np.load("HHL.npy"), op, rbf_backend=backend)
    dom, support, hhl, hfl = domain(source, area, op, geom[0])
    print("geometry", monotonic() - start)
    with np.load(withheld) as m:
        x, y, cut = lattice(m, area)
        np.testing.assert_array_equal(dom.x, x)
        np.testing.assert_array_equal(dom.y, y)
        if (
            m["hour"] != 313
            or len(m["excluded"]) != 83
            or len(m["context"]) != 685
            or set(m["context"]) & set(m["excluded"])
        ):
            raise ValueError("invalid conditioning")
        target = m["speed"][cut]
        data = dict(
            x=x,
            y=y,
            support=support.astype("f4"),
            hour=m["hour"],
            ml=target,
            excluded=m["excluded"],
            target_sha256=digest(withheld),
            static_sha256=dom.digest,
        )
    states = []
    for h in [0, 1]:
        start = monotonic()
        state = remap_wind(dom, geom, op, hhl, hfl, h, backend)
        if np.abs(state.w).max() > 100:
            raise ValueError("excessive vertical wind")
        states.append(state)
        print("remap", h, monotonic() - start)
    base = sum(np.hypot(*dom.mesh.at10(w)) for w in states) / 2
    for name, fraction in [("diagnostic", 0.0), ("hybrid", 0.75)]:
        start = monotonic()
        values = dom.hour(*states, base + support * (target - base), fraction, increments=True)
        if not np.isfinite(values["max_flux_error"]) or values["max_flux_error"] > 1e-8:
            raise ValueError("closure")
        for k, v in values.items():
            data[name + "_" + k] = v.astype("f4") if np.ndim(v) else v
        print(
            name,
            "seconds",
            monotonic() - start,
            "max speed",
            values["speed"].max(),
            "closure",
            values["max_flux_error"],
        )
    save(Path("lv95.npz"), **data)


if __name__ == "__main__":
    mode, src, area, *rest = sys.argv[1:]
    if mode == "weights":
        weights(Path(src), area)
    elif mode == "run":
        run(Path(src), area, Path(rest[0]))
    else:
        raise ValueError(mode)
