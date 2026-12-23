"""Match Gaudergrat vertical sections with the following horizontal ridge sweeps."""

import os
from pathlib import Path
import warnings
import zipfile

import netCDF4 as nc
import numpy as np
import pandas as pd
from PIL import Image
from pyproj import Transformer
from lidar import read

OUT = Path(os.environ["OUT"])
BINS = np.arange(-270, 271, 90)
COLS = [f"r{x:+d}" for x in BINS]


def rhe():
    rows = []
    with zipfile.ZipFile("RHE.zip") as archive:
        for name in archive.namelist():
            with nc.Dataset("memory", memory=archive.read(name)) as f:
                assert f.Timezone == "UTC+1" and f["time"][0] == 0
                stamp = pd.Timestamp(f["time"].units.split("since ")[1])
                if not rows:
                    tr = Transformer.from_crs(4326, 2056, always_xy=True)
                    e, n = tr.transform(f["lon"][:].data, f["lat"][:].data)
                    e0, n0 = tr.transform(f.LiDAR_Lon, f.LiDAR_Lat)
                    z = f["z"][:].data
                    mask = f["mask"][:].data
                    coord = [f[k][:].data for k in ["lon", "lat", "mask", "z"]]
                else:
                    assert all(
                        np.array_equal(f[k][:].data, q)
                        for k, q in zip(["lon", "lat", "mask", "z"], coord)
                    )
                rows.append((stamp, f["rad_vel"][:].data, f["snr"][:].data))
    times, v, s = map(np.stack, zip(*sorted(rows, key=lambda x: x[0])))
    return pd.DatetimeIndex(times), v, s, mask, z, e, n, round(e0), round(n0)


def local(vel, snr, mask, sel, threshold=None, mad=0.9):
    """Take spatial medians only for clusters of consistent velocities."""
    u = vel[:, sel]
    keep = (mask[:, sel] == 1) & np.isfinite(u)
    if threshold is not None:
        keep &= snr[:, sel] > threshold
    w = np.where(keep, u, np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        value = np.nanmedian(w, axis=1)
        diff = abs(w - value[:, None])
        fail = np.nanmedian(diff, axis=1) > mad
    fail |= (diff <= 1.25).sum(1) < max(4, 0.35 * u.shape[1])
    return np.where(fail | (abs(value) >= 15), np.nan, value)


def summarize(tag, y, ref, t, minimum=1):
    results = []
    for sign in [-1, 1]:
        required = [0, 3, 6] if tag.endswith("three") else range(7)
        ok = (ref * sign >= minimum) & np.isfinite(y[:, required]).all(1)
        # Set horizontal coordinate positive downstream and radial speed positive with the flow.
        a = pd.DataFrame(y[ok, ::sign] * sign, index=t[ok].normalize(), columns=BINS)
        if a.empty:
            continue
        metrics = {
            "rise": a[0] - a[-270],
            "drop": a[0] - a[270],
            "crest_excess": a[0] - (a[-270] + a[270]) / 2,
            "near_excess": a[0] - (a[-90] + a[90]) / 2,
            "inner_minus_outer": a[[-90, 0, 90]].mean(axis=1)
            - a[[-270, -180, 180, 270]].mean(axis=1),
        }
        if tag.endswith("three"):
            metrics = {key: metrics[key] for key in ("rise", "drop", "crest_excess")}
            a.loc[:, [-180, -90, 90, 180]] = np.nan
        for name, b in metrics.items():
            daily = b.groupby(level=0).mean()
            loo = [b[b.index != day].mean() for day in daily.index]
            results.append(
                dict(
                    test=tag,
                    sign=sign,
                    n=len(a),
                    days=len(daily),
                    metric=name,
                    mean=b.mean(),
                    median=b.median(),
                    positive=(b > 0).sum(),
                    equal_day=daily.mean(),
                    omit_min=min(loo),
                    omit_max=max(loo),
                    **dict(zip(COLS, a.mean())),
                )
            )
    return results


def run():
    t, v, s, mask, height, e, n, e0, n0 = rhe()
    x, z, t0, vr, sr, mr = read()
    rhi = pd.DatetimeIndex(t0)
    order = rhi.argsort()
    rhi = rhi[order]
    assert rhi.is_unique and t.is_unique and len(t) == 389 and len(rhi) == 390
    ip = rhi.get_indexer(t, method="pad")
    lag = (t - rhi[ip]).total_seconds()
    assert len(set(ip)) == len(t) and lag.min() >= 235 and lag.max() <= 238
    X, Z = np.meshgrid(x, z)

    def section(r, alt, dr=60, dz=30, threshold=None):
        sel = (abs(X - r) <= dr) & (abs(Z - alt) <= dz)
        return local(vr, sr, mr, sel, threshold)[order[ip]]

    dem = np.asarray(Image.open("gg.tif"))
    assert dem.shape == (1500, 1500)

    def terrain(east, north):
        i = ((1194000 - north) / 2).astype(int)
        j = ((east - 2778000) / 2).astype(int)
        return dem[i.clip(0, 1499), j.clip(0, 1499)]

    az = np.degrees(np.arctan2(e - e0, n - n0)) % 360
    dist = np.hypot(e - e0, n - n0)
    theta = np.arange(275, 326, 0.25)
    radii = np.arange(650, 1050, 2)
    elevations = terrain(
        e0 + radii * np.sin(np.deg2rad(theta[:, None])),
        n0 + radii * np.cos(np.deg2rad(theta[:, None])),
    )
    ridge = radii[np.argmax(elevations, axis=1)]
    offset = dist - np.interp(az, theta, ridge)
    agl = height - terrain(e, n)
    fullmask = np.broadcast_to(mask, v.shape)

    def cells(j, center=300, width=10, shift=0):
        return (
            (abs(az - center) < width)
            & (abs(offset - j - shift) < 45)
            & np.isclose(height, 2306, atol=0.01, rtol=0)
        )

    def horizontal(center=300, width=10, shift=0, threshold=None, mad=0.9):
        return np.array(
            [local(v, s, fullmask, cells(j, center, width, shift), threshold, mad) for j in BINS]
        ).T

    w = horizontal()
    hi = np.array([section(800 + j, 2370) for j in BINS]).T
    ref = section(800, 2490, 150, 60)
    match = np.isfinite(w + hi).all(1)
    rows = []
    for tag, y, direction, threshold in [
        ("primary", w, ref, 1),
        ("primary_three", w, ref, 1),
        ("snr_three", horizontal(threshold=1), section(800, 2490, 150, 60, 1), 1),
        ("early", w, np.where(t.day <= 5, ref, np.nan), 1),
        ("weak_cut", w, ref, 0.5),
        ("strong_cut", w, ref, 1.5),
        ("higher_reference", w, section(800, 2580, 150, 60), 1),
        ("near_reference", w, section(800, 2400, 150, 30), 1),
        ("shift_minus30", horizontal(shift=-30), ref, 1),
        ("shift_plus30", horizontal(shift=30), ref, 1),
        ("narrow", horizontal(width=5), ref, 1),
        ("south", horizontal(295, 5), ref, 1),
        ("north", horizontal(305, 5), ref, 1),
        ("strict_mad", horizontal(mad=0.5), ref, 1),
        ("snr_gt_1", horizontal(threshold=1), section(800, 2490, 150, 60, 1), 1),
        ("paired_lower", w, np.where(match, ref, np.nan), 1),
        ("paired_upper", hi, np.where(match, ref, np.nan), 1),
        ("paired_lower_minus_upper", w - hi, np.where(match, ref, np.nan), 1),
    ]:
        rows.extend(summarize(tag, y, direction, t, threshold))

    def save(name, df):
        df.to_csv(OUT / (name + ".csv"), float_format="%.6f", index=False)

    save("sensitivity", pd.DataFrame(rows))
    data = pd.DataFrame(w, columns=COLS)
    data.insert(0, "rhe_clock", t)
    data["rhi_clock"] = rhi[ip]
    data["upper_reference"] = ref
    data["accepted"] = (abs(ref) >= 1) & np.isfinite(w).all(1)
    data["paired"] = data.accepted & match
    data[["upper_" + c for c in COLS]] = hi
    save("scans", data)
    info = []
    for j in BINS:
        g = cells(j) & (mask == 1)
        assert np.all((e[g] > 2778000) & (e[g] < 2781000) & (n[g] > 1191000) & (n[g] < 1194000))
        info.append(
            dict(
                offset=j,
                pixels=g.sum(),
                agl_min=agl[g].min(),
                agl_median=np.median(agl[g]),
                agl_max=agl[g].max(),
                snr_gt_one=(s[:, g] > 1).mean(),
                n=np.isfinite(w[:, list(BINS).index(j)]).sum(),
            )
        )
    save("geometry", pd.DataFrame(info))
    # Timing check only. The external mast never sets the sign of a profile.
    obs = pd.read_csv("obs/PAR2.csv", index_col="measure_date", parse_dates=True)
    comp = -obs.VW_30MIN_MEAN * np.cos(np.deg2rad(obs.DW_30MIN_MEAN - 298))
    clock = []
    for dh in range(-3, 3):
        stamp = (t.tz_localize("UTC") + pd.Timedelta(hours=dh)).ceil("30min")
        for label, q in [("near", w[:, 0]), ("crest", w[:, 3]), ("upper", ref)]:
            y = comp.reindex(stamp).to_numpy()
            ok = np.isfinite(y + q)
            clock.append(
                dict(hours_added=dh, location=label, n=ok.sum(), r=np.corrcoef(y[ok], q[ok])[0, 1])
            )
    save("clock", pd.DataFrame(clock))
    print(
        "pairs",
        len(data),
        "complete",
        np.isfinite(w).all(1).sum(),
        "usable",
        data.accepted.sum(),
        "both",
        data.paired.sum(),
    )
    print(
        "RHI/RHE lag",
        lag.min(),
        lag.max(),
        "terrain crest distance",
        np.percentile(ridge[abs(theta - 300) < 10], [0, 50, 100]),
    )


if __name__ == "__main__":
    run()
