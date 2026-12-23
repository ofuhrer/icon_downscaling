"""Publish compact native indicators and a 1 km scale check on the Swiss domain."""

from pathlib import Path
import os
import sys
import numpy as np
import netCDF4 as nc
from extract import D, publish
from indices import PERIODS, METRICS


def export(key, small):
    g = np.load(D / "grid.npz")
    is_h = key == "H"
    mask = g["interior" if is_h else "swiss"]
    coarse = g["ch"]
    ix = list(range(24))
    if small:
        ix = [0]
    for i in ix:
        assert (D / f"stats{key}{i:02}.ready").exists()
    native = np.concatenate([np.load(D / f"stats{key}{i:02}.npz")["ind"] for i in ix], axis=-1)
    if small:
        print(native.shape, np.nanmin(native), np.nanmax(native))
        return
    assert native.shape == (17, 8, mask.sum())
    assert (D / f"stats{key}24.ready").exists()
    aggregated = np.load(D / f"stats{key}24.npz")["ind"]
    series = []
    for j in range(12):
        block = np.load(D / f"{key}{j + 1:02}.npz")
        assert np.allclose(block["mean"][mask], native[j + 5, 0], atol=1.0e-4)
        assert np.allclose(block["peak"][mask], native[j + 5, 2])
        series.append(block["series"])
    xx, yy = (g["a"], g["b"]) if is_h else np.meshgrid(g["e"], np.sort(g["n"]))
    site = np.argmin(
        (g["x"][coarse, None] - g["sx"]) ** 2 + (g["y"][coarse, None] - g["sy"]) ** 2, axis=0
    )
    hourly = np.concatenate(series)
    name = {"H": "HICAR_200m", "M": "MLWind_250m", "R": "REA-L_1km_on_250m"}[key]
    root = Path(os.environ["PRODUCTS"])
    root.mkdir(parents=True, exist_ok=True)
    target = root / (name + ".nc")
    stage = root / (name + f".{os.getpid()}.partial")
    with nc.Dataset(stage, "w") as f:
        f.title = name + " | 2020 Swiss 10 m wind speed indicators"
        f.time_definition = "UTC hours ending 2020-01-01 01 to 2021-01-01 00. DJF combines Jan, Feb and Dec of 2020."
        f.domain = (
            "swissBOUNDARIES3D 2020-01, centre inside Switzerland. Pooled days, linear quantile."
        )
        f.source = {
            "H": "swiss_200m_wind_2020_monthly_v2, 0294a983, hourly scalar mean",
            "M": "WmeanH, all-station posterior mean, v1",
            "R": "SEK full_grid/switzerland NWP_WSPEED_10M_AV, remapped ICON REA-L",
        }[key]
        f.createDimension("period", 17)
        f.createVariable("period", str, ("period",))[:] = np.array(PERIODS, dtype=object)
        for tag, xx0, yy0, valid, values in [
            ("native", xx, yy, mask, native),
            ("scale_check", g["x"], g["y"], coarse, aggregated),
        ]:
            grp = f.createGroup(tag)
            grp.crs = "EPSG:2056"
            grp.createDimension("y", len(valid))
            grp.createDimension("x", valid.shape[1])
            for var, z in [("easting", xx0), ("northing", yy0)]:
                coord = grp.createVariable(var, "f4", ("y", "x"), zlib=True, complevel=2)
                coord.units = "m"
                coord[:] = z
            for k, metric in enumerate(METRICS):
                v = grp.createVariable(
                    metric, "f4", ("period", "y", "x"), zlib=True, complevel=2, fill_value=-9999.0
                )
                v.units = "m s-1" if k < 4 else "%"
                v.coordinates = "easting northing"
                if k >= 4:
                    v.threshold_units = "km h-1, closed bands and strict outer inequalities"
                plane = np.full(valid.shape, -9999.0, dtype=np.float32)
                for j in range(17):
                    plane[valid] = values[j, k]
                    v[j] = plane
    with nc.Dataset(stage) as f:
        for tag, valid, values in [("native", mask, native), ("scale_check", coarse, aggregated)]:
            for k, metric in enumerate(METRICS):
                v = f[tag][metric]
                for j in range(17):
                    assert np.array_equal(v[j].compressed(), values[j, k])
    os.replace(stage, target)
    target.with_suffix(".ready").touch()
    publish(
        "atlas" + key,
        annual=native[0],
        regional=aggregated[0],
        cycle=native.mean(axis=2, dtype=np.float64),
        sites=hourly[:, site],
        coarse_hourly_mean=hourly.mean(axis=1),
    )
    print(target, target.stat().st_size, flush=True)


if __name__ == "__main__":
    export(sys.argv[1], "test" in sys.argv)
