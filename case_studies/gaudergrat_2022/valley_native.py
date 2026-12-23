"""Recover native lowest-level winds, horizontal RBF, and actual prepared forcing."""

from datetime import datetime, timedelta
from pathlib import Path
import netCDF4 as nc
import numpy as np

base = Path("../32km_200m")
start = datetime(2022, 5, 2)
with nc.Dataset(base / "domain.nc") as f:
    z = f["topo"][:].data
    axis = f["x"][:].data
    z1 = f["HFL"][0].data
    assert np.array_equal(axis, np.arange(-16000, 16001, 200))
with nc.Dataset(base / "static/rea_l_weights.nc") as f:
    idx = f["donor_index"][:].data
    weight = f["weight"][:].data
    assert f.method == "int2lm_gaussian_kernel_solve_nearest10_v2"
    np.testing.assert_allclose(weight.sum(1), 1, atol=1e-5)
native = []
prepared = []
hours = []
for h in range(42):
    valid = start + timedelta(hours=h)
    with nc.Dataset(base / "forcing" / valid.strftime("%Y%m%dT%H0000.nc")) as f:
        assert nc.num2date(f["time"][0], f["time"].units).isoformat() == valid.isoformat()
        np.testing.assert_allclose(f["HFL"][0], z1, atol=0.01)
        prepared.append([f[k][0, 0].data for k in ("U", "V")])
    if h not in [*range(12, 21), *range(33, 38)]:
        continue
    root = Path("../native-6011182" if h == 36 else "../native-6011190")
    assert root.with_suffix(".ready").exists()
    with nc.Dataset(root / f"column-{h}.nc") as f:
        assert (
            f.valid_time == valid.isoformat() + "Z"
            and f.horizontal_grid_uuid == "17643da2574959b644d254a3cd6e2bc0"
        )
        if not hours:
            with nc.Dataset(base / "domain.nc") as domain:
                lat, lon = (
                    np.deg2rad(domain[k][:].data.astype(float)).reshape(-1, 1)
                    for k in ("lat", "lon")
                )
            dy = f["clat"][:].data[idx] - lat
            dx = (f["clon"][:].data[idx] - lon) * np.cos(lat)
            r = 6371000 * np.hypot(dx, dy)
            assert r.min(1).max() < 1200
            nearest = idx[np.arange(len(idx)), r.argmin(1)].reshape(z.shape)
            ground = f["HHL"][0].data[nearest]
            agl = (f["HHL"][1].data[nearest] - ground) / 2
            assert (agl > 0).all()
        fields = []
        for k in ["U", "V"]:
            a = f[k][0].filled(np.nan)
            donors = a[idx]
            rb = np.clip((weight * donors).sum(1), donors.min(1), donors.max(1))
            fields.append([a[nearest], rb.reshape(z.shape)])
        native.append(fields)
        hours.append(h)
out = dict(
    axis=axis,
    terrain=z,
    hicar_agl=z1 - z,
    native_ground=ground,
    native_agl=agl,
    nearest=nearest,
    prepared=np.array(prepared),
    hours=hours,
    native=np.array(native, dtype="f4"),
)
np.savez_compressed("native.part.npz", **out)
with np.load("native.part.npz") as check:
    for k, v in out.items():
        assert np.isfinite(v).all()
        np.testing.assert_array_equal(v, check[k])
Path("native.part.npz").rename("native.npz")
print("Native and prepared", hours, agl.min(), agl.max(), np.max(abs(out["native"])))
