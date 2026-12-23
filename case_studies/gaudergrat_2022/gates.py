"""Build fixed verification samples from the gridded Gaudergrat scans."""

from pathlib import Path
import argparse
import zipfile

import netCDF4 as nc
import numpy as np
import pandas as pd
from PIL import Image
from pyproj import Transformer


EPOCH = pd.Timestamp("2022-05-02")
BINS = np.arange(-270, 271, 90)
CRS = Transformer.from_crs(4326, 2056, always_xy=True)


def ridge_geometry(e, n, e0, n0, dem):
    # Preserve the original LV95 scan binning to reproduce the frozen catalogue.
    e0, n0 = round(e0), round(n0)
    az = np.rad2deg(np.arctan2(e - e0, n - n0)) % 360
    dist = np.hypot(e - e0, n - n0)
    theta = np.arange(275, 326, 0.25)
    radii = np.arange(650, 1050, 2)
    z = dem(
        e0 + radii * np.sin(np.deg2rad(theta[:, None])),
        n0 + radii * np.cos(np.deg2rad(theta[:, None])),
    )
    return az, dist - np.interp(az, theta, radii[z.argmax(axis=1)])


def extract(root, scans):
    catalog = pd.read_csv(scans, parse_dates=["rhe_clock", "rhi_clock"])
    im = np.asarray(Image.open(root / "gg.tif"))
    assert im.shape == (1500, 1500)

    def dem(e, n):
        j = ((1194000 - n) / 2).astype(int)
        i = ((e - 2778000) / 2).astype(int)
        return im[j.clip(0, 1499), i.clip(0, 1499)]

    use = catalog.rhe_clock.dt.day.isin([2, 3])
    result = []
    for mode in ["RHE", "RHI"]:
        bytime = {r[mode.lower() + "_clock"]: r for _, r in catalog[use].iterrows()}
        seen = set()
        with zipfile.ZipFile(root / (mode + ".zip")) as archive:
            for name in archive.namelist():
                with nc.Dataset("scan", memory=archive.read(name)) as f:
                    t = pd.Timestamp(f["time"].units.split("since ")[1])
                    if t not in bytime:
                        continue
                    assert t not in seen and f.Timezone == "UTC+1" and f["time"][0] == 0
                    seen.add(t)
                    row = bytime[t]
                    lon, lat, z0 = f.LiDAR_Lon, f.LiDAR_Lat, f.LiDAR_Elevation
                    assert z0 == 2306
                    e0, n0 = CRS.transform(lon, lat)
                    e, n = CRS.transform(f["lon"][:].data, f["lat"][:].data)
                    z, v, m, snr, r = (
                        f[k][:].data for k in ("z", "rad_vel", "mask", "snr", "dists")
                    )
                    if mode == "RHE":
                        az, offset = ridge_geometry(e, n, e0, n0, dem)
                        take = (abs(az - 300) < 10) & (abs(offset) < 370) & (abs(z - z0) < 0.01)
                    else:
                        offset = r - 800
                        take = (abs(offset) <= 390) & (z >= 2339.99) & (z <= 2550.01)
                    assert (e[take] > 2778000).all() and (e[take] < 2781000).all()
                    assert (n[take] > 1191000).all() and (n[take] < 1194000).all()
                    data = pd.DataFrame(
                        dict(
                            event=row.rhe_clock,
                            mode=mode,
                            clock=t,
                            sec=int((t - EPOCH).total_seconds()),
                            gate=np.flatnonzero(take),
                            accepted=row.accepted,
                            ref=row.upper_reference,
                            e=e[take],
                            n=n[take],
                            e0=e0,
                            n0=n0,
                            z=z[take],
                            z0=z0,
                            terrain=dem(e[take], n[take]),
                            offset=offset[take],
                            range_m=r[take],
                            obs=v[take],
                            valid=(m[take] == 1) & np.isfinite(v[take]),
                            snr=snr[take],
                        )
                    )
                    result.append(data)
        assert seen == set(bytime)
    table = pd.concat(result, ignore_index=True).sort_values(["event", "mode", "gate"])
    # Independent reproduction of all original median, scatter and count gates.
    for (t, mode), group in table.groupby(["event", "mode"]):
        row = catalog[catalog.rhe_clock == t].iloc[0]
        for j in BINS:
            sel = select(group, mode, j)
            expected = row[("upper_" if mode == "RHI" else "") + f"r{j:+d}"]
            np.testing.assert_allclose(qc(group[sel]), expected, atol=1e-6, equal_nan=True)
        if mode == "RHI":
            np.testing.assert_allclose(
                qc(group[select(group, "ref", 0)]), row.upper_reference, atol=1e-6, equal_nan=True
            )
    return table


def select(g, mode, center):
    if mode == "ref":
        return (g.offset.abs() <= 150) & ((g.z - 2490).abs() <= 60)
    if mode == "RHI":
        return ((g.offset - center).abs() <= 60) & ((g.z - 2370).abs() <= 30)
    return (g.offset - center).abs() < 45


def qc(g):
    v = g.obs[g.valid].values
    if len(v) < 4:
        return np.nan
    value = np.median(v)
    diff = abs(v - value)
    if np.median(diff) > 0.9 or abs(value) >= 15 or (diff <= 1.25).sum() < max(4, 0.35 * len(g)):
        return np.nan
    return value


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("scans", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    table = extract(a.root, a.scans)
    print(table.groupby("mode").agg({"event": "nunique", "valid": "sum", "sec": "min"}))
    table.to_csv(a.output, index=False)
