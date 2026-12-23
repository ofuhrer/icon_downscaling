"""Reduce a validated segment on a CPU node for beam and station verification."""

import json
import os
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np
from pyproj import Transformer


def subset(axis, width):
    idx = np.flatnonzero(abs(axis) <= width)
    return slice(idx[0], idx[-1] + 1)


def read(v):
    a = np.asarray(np.ma.filled(v, np.nan))
    if not np.isfinite(a).all():
        raise ValueError("non-finite sample")
    return a


def reduce(run, context, dst):
    s = json.loads((run / "segment.json").read_text())
    assert s["status"] == "complete" and s["output_profile"] == "lidar"
    assert not s["validation_warnings"]
    cfg = json.loads((run.parent / "domain.json").read_text())
    crs = f"+proj=aeqd +lat_0={cfg['center_lat']} +lon_0={cfg['center_lon']} +datum=WGS84 +units=m"
    with nc.Dataset(s["static"]) as f:
        x, y = read(f["x"][:]), read(f["y"][:])
        terrain = read(f["topo"][:])
        blend = read(f["topo_blend_weight"][:]) if "topo_blend_weight" in f.variables else None
    dx = cfg["dx_m"]
    assert np.allclose(np.diff(x), dx) and np.array_equal(x, y)
    with np.load(context) as c:
        near = np.hypot(c["x"] - 2779824, c["y"] - 1192219) < 15000
        sx, sy = Transformer.from_crs(2056, crs, always_xy=True).transform(
            c["x"][near], c["y"][near]
        )
        i = np.argmin(abs(x[:, None] - sx), axis=0)
        j = np.argmin(abs(y[:, None] - sy), axis=0)
        result = dict(
            station=c["ids"][near],
            sx=sx,
            sy=sy,
            sx_cell=x[i],
            sy_cell=y[j],
            station_z=terrain[j, i],
            station_alt=c["station_elevation"][near],
            unblended=(
                np.maximum(abs(x[i]), abs(y[j])) <= x[-1] - cfg["topography_blend_width_km"] * 1000
            ),
        )
        if blend is not None:
            result["blend"] = blend[j, i]
    # A 3 km square around the ridge contains the crossing and the reference volume.
    b = subset(x, 1500 + dx)
    c8 = subset(x, 4000)
    result.update(
        axis=x[b],
        axis8=x[c8],
        surface=terrain[b, b],
        surface8=terrain[c8, c8],
        crs=crs,
        dx=dx,
        run=str(run),
        source=(run / "coordinator.txt").read_text().strip(),
        model=s["hicar_commit"],
        extent=cfg["width_km"],
    )
    fields = {name: [] for name in ("time", "u", "v", "w", "u10", "v10", "mast_u", "mast_v")}
    files = sorted((run / "output").glob("*.nc"))
    assert len(files) == s["output_files"]
    for path in files:
        with nc.Dataset(path) as f:
            f.set_auto_mask(True)
            t = f["time"]
            stamp = nc.num2date(t[:], t.units, calendar=getattr(t, "calendar", "standard"))
            sec = nc.date2num(stamp, "seconds since 2022-05-02 00:00:00")
            fields["time"].append(np.rint(sec).astype(int))
            assert f["w"].dimensions == ("time", "level", "lat_y", "lon_x")
            assert "including u/v" in f["w"].description
            assert f["u"].dimensions[-1] == "lon_u" and f["v"].dimensions[-2] == "lat_v"
            z = read(f["z"][:28, b, b])
            assert np.all(np.diff(z, axis=0) > 0) and z[-1].min() > 2610
            if "z" not in result:
                result["z"] = z
                xx, yy = Transformer.from_crs(4326, crs, always_xy=True).transform(
                    read(f["lon"][b, b]), read(f["lat"][b, b])
                )
                assert (
                    np.max(abs(xx - x[b][None, :])) < 1.5 and np.max(abs(yy - y[b][:, None])) < 1.5
                )
            else:
                np.testing.assert_allclose(z, result["z"], atol=0.01)
            for begin in range(0, len(stamp), 12):
                h = slice(begin, begin + 12)
                plus = slice(b.start, b.stop + 1)
                u = read(f["u"][h, :28, b, plus])
                v = read(f["v"][h, :28, plus, b])
                fields["u"].append((u[:, :, :, :-1] + u[:, :, :, 1:]) * 0.5)
                fields["v"].append((v[:, :, :-1, :] + v[:, :, 1:, :]) * 0.5)
                fields["w"].append(read(f["w"][h, :28, b, b]))
                for k in ["u", "v"]:
                    a = f[k + "10m"][h]
                    fields[k + "10"].append(read(a[:, c8, c8]))
                    fields["mast_" + k].append(read(a[:, j, i]))
    result.update({k: np.concatenate(v) for k, v in fields.items()})
    assert len(result["time"]) == s["output_times"] and np.all(np.diff(result["time"]) == 300)
    assert (
        result["u"].shape
        == result["v"].shape
        == result["w"].shape
        == (s["output_times"], *result["z"].shape)
    )
    tmp = dst.with_suffix(".partial.npz")
    np.savez_compressed(tmp, **result)
    with np.load(tmp) as check:
        for k, v in result.items():
            assert np.array_equal(check[k], v), k
    assert not dst.exists()
    os.replace(tmp, dst)
    dst.with_suffix(".ready").touch()
    print(dst, dst.stat().st_size, result["time"][[0, -1]], result["u"].shape, result["station"])


if __name__ == "__main__":
    reduce(*(Path(p) for p in sys.argv[1:]))
