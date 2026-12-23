"""Retain native REA-L columns within 4 km of the experiment before any remapping."""

import datetime as dt
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np
from pyproj import Transformer


def extract(h):
    expected = (dt.datetime(2022, 5, 2) + dt.timedelta(hours=h)).isoformat() + "Z"
    with nc.Dataset(f"column-{h}.nc") as f:
        assert f.valid_time == expected and f.product_type == "icon_native_atmospheric_state"
        lat, lon = [np.rad2deg(f[k][:].data) for k in ("clat", "clon")]
        e, n = Transformer.from_crs(4326, 2056, always_xy=True).transform(lon, lat)
        r = np.hypot(e - 2779824, n - 1192219)
        idx = np.flatnonzero(r <= 4000)
        assert len(idx) >= 12
        d = dict(hour=h, cell=idx, e=e[idx], n=n[idx], distance=r[idx])
        for key in ("HHL", "U", "V", "W"):
            # A whole level occupies one chunk. Gather after reading each slice.
            top = 41 if key in ("W", "HHL") else 40
            d[key] = np.stack([np.ma.filled(f[key][i, :][idx], np.nan) for i in range(top)])
    assert all(np.isfinite(x).all() for x in d.values())
    assert (np.diff(d["HHL"], axis=0) > 0).all()
    assert np.all(d["HHL"][-1] > 2550)
    assert 0 < d["distance"].min() < 1000
    path = Path(f"native-{h}.npz")
    assert not path.exists()
    tmp = path.with_suffix(".partial.npz")
    np.savez_compressed(tmp, **d)
    with np.load(tmp) as a:
        assert all(np.array_equal(a[k], v) for k, v in d.items())
    tmp.rename(path)
    path.with_suffix(".ready").touch()
    print(expected, len(idx), r[idx].min(), d["HHL"][0, r[idx].argmin()])


if __name__ == "__main__":
    extract(int(sys.argv[1]))
