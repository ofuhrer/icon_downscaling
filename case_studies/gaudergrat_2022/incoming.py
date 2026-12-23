"""Recover the actual hourly HICAR input winds, after hicarprep and before HICAR."""

import hashlib
import os
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from preprocessing.hicarprep.rotation import hicar_grid_rotation, earth_to_grid_wind


def extract(work, core, dst):
    with np.load(core) as d:
        result = {k: d[k] for k in ("axis", "surface", "crs", "dx", "extent")}
        zref = d["z"]
        assert str(d["run"]).split("/run-")[0] == str(work)
    with (work / "domain.nc").open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    with nc.Dataset(work / "domain.nc") as static:
        x = static["x"][:].data
        assert np.array_equal(x, static["y"][:].data)
        a = result["axis"]
        sl = slice(np.searchsorted(x, a[0]), np.searchsorted(x, a[-1]) + 1)
        np.testing.assert_array_equal(x[sl], a)
        sine, cosine = hicar_grid_rotation(
            static["lat"][:].data, static["lon"][:].data, dx_m=int(result["dx"])
        )
    records = (work / "forcing-41.txt").read_text().splitlines()
    assert len(records) == 42
    fields = []
    for h, line in enumerate(records):
        path = Path(line.strip('"'))
        assert path.with_suffix(".nc.ready").is_file()
        with nc.Dataset(path) as f:
            assert (
                f.static_sha256 == digest
                and f.target_w_vertical_coordinate == "authoritative_static_HFL"
            )
            assert f.target_w_terrain_wind_basis == "HICAR_grid_relative"
            t = f["time"]
            date = nc.num2date(t[0], t.units, calendar=getattr(t, "calendar", "standard"))
            assert nc.date2num(date, "hours since 2022-05-02 00:00:00") == h
            z = f["HFL"][:28, sl, sl].data
            if h == 0:
                result["z"] = z
                print("maximum HFL to output height discrepancy (m)", np.max(abs(z - zref)))
                np.testing.assert_allclose(z, zref, atol=0.05, rtol=0)
            else:
                np.testing.assert_array_equal(z, result["z"])
            u, v, w = [np.ma.filled(f[k][0, :28, sl, sl], np.nan) for k in ("U", "V", "W")]
            ug, vg = earth_to_grid_wind(u, v, sine[sl, sl], cosine[sl, sl])
            fields.append([ug, vg, w])
    arr = np.asarray(fields)
    assert np.isfinite(arr).all() and arr.shape == (42, 3, *zref.shape)
    result.update(
        u=arr[:, 0], v=arr[:, 1], w=arr[:, 2], time=np.arange(42) * 3600, static_sha256=digest
    )
    tmp = dst.with_suffix(".partial.npz")
    np.savez_compressed(tmp, **result)
    with np.load(tmp) as d:
        assert all(np.array_equal(d[k], val) for k, val in result.items())
    assert not dst.exists()
    os.replace(tmp, dst)
    dst.with_suffix(".ready").touch()
    print(dst, arr.shape, digest)


if __name__ == "__main__":
    extract(*(Path(p) for p in sys.argv[1:]))
