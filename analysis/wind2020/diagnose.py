"""Trace large native hourly extremes to terrain, adjacent cells and the wind profile."""

import numpy as np
import netCDF4 as nc
from extract import hfile, chunk, G, D, publish, SPEED, WMAX, REA, YEAR
from datetime import timedelta
import sys


def trace(months):
    geo = np.load(D / "grid.npz")
    ch = geo["interior"]
    elev = geo["topo"]
    a, b = geo["a"], geo["b"]
    centres = np.zeros(ch.shape, dtype="i2")
    peaks = np.full(ch.shape, -np.inf, dtype="f4")
    ten = peaks.copy()
    nh = np.zeros(ch.shape, dtype="i4")
    stations = []
    tops = []
    flags = []
    for j in months:
        assert (D / f"H{j:02}.ready").exists()
        f = np.load(D / f"H{j:02}.npz")
        p = f["peak"]
        win = p > peaks
        centres[win] = f["peakhr"][win]
        peaks[win] = p[win]
        ten = np.fmax(ten, f["peak10"])
        nh += f["high"]
        stations.append(f["station"])
        tops.append(f["tops"])
        flags.append(f["flags"])
    label = "trial" if len(months) < 12 else "annual"
    publish(
        label + "H",
        station=np.concatenate(stations),
        flags=np.concatenate(flags),
        tops=np.concatenate(tops),
        peaks=peaks,
        ten=ten,
        nh=nh,
        centres=centres,
    )
    print(
        "max, max10, cell-hours, cells",
        peaks[ch].max(),
        ten[ch].max(),
        nh[ch].sum(),
        (nh[ch] > 0).sum(),
        flush=True,
    )
    # Trace the strongest event in each of up to eight different 10 km neighbourhoods.
    order = np.argsort(np.where(ch, peaks, -np.inf).ravel())[::-1]
    chosen = []
    for p in order[:5000]:
        r, c = np.unravel_index(p, ch.shape)
        if all((r - i) ** 2 + (c - k) ** 2 >= 50**2 for i, k in chosen):
            chosen.append((r, c))
        if len(chosen) == 8:
            break
    # Also inspect the original Sabine location.
    i, k = np.unravel_index(
        np.argmin((geo["lat"] - 46.09474) ** 2 + 0.47 * (geo["lon"] - 7.86293) ** 2), ch.shape
    )
    targets = [(r, c, centres[r, c]) for r, c in chosen] + [(i, k, 40 * 24 + 13)]
    tables = []
    patches = []
    for r, c, hr in targets:
        dt = YEAR + timedelta(hours=int(hr) - 1)
        j = 4 + (dt.day - 1) * 2 + dt.hour // 12
        path = hfile(dt.strftime("%Y-%m"), j)
        record = dt.hour % 12
        z = (slice(r - 5, r + 6), slice(c - 5, c + 6))
        with nc.Dataset(path) as f:
            wind = f[SPEED][record][z].filled(np.nan)
            vmax = f[WMAX][record, r, c].item()
            profile = f["wind_speed_agl_mean_1h"][record, :, r, c].filled(np.nan)
            u = f["u10m_mean_1h"][record, r, c].item()
            v = f["v10m_mean_1h"][record, r, c].item()
            iteration = int(f.getncattr("wind.wind_iterations"))
            assert f.getncattr("wind.Sx") == "T"
            assert float(f.getncattr("wind.alpha_const")) == 1.0
        x = int((a[r, c] - 2474000) // 250)
        y = int((b[r, c] - 1059000) // 250)
        d, idx = divmod(int(hr) + 87648, 24)
        ref = []
        for key in [REA, "NWP_WSPEED_ml80", "NWP_WSPEED_ml71"]:
            ref.append(chunk(G, key, d)[idx, y, x])
        row = [
            hr,
            r,
            c,
            geo["lat"][r, c],
            geo["lon"][r, c],
            elev[r, c],
            geo["topo_driving"][r, c],
            np.degrees(geo["slope_rad"][r, c]),
            geo["glacier_fraction"][r, c],
            elev[r, c] - np.mean(elev[z]),
            wind[5, 5],
            vmax,
            np.hypot(u, v),
            np.nanmedian(wind[4:7, 4:7]),
            np.nanmedian(wind),
            *profile,
            *ref,
            iteration,
            nh[r, c],
        ]
        tables.append(row)
        patches.append([wind, elev[z]])
        print(dt, np.round(row, 2), flush=True)
    publish(
        label + "trace",
        table=tables,
        patches=patches,
        columns="end_hour row col lat lon elevation parent_height slope glacier tpi v10 sustained10 vector median3 median11 v50 v75 v100 v125 v150 v200 v250 rea10 rea80 rea71 iterations count60".split(),
    )


if __name__ == "__main__":
    trace([2] if "test" in sys.argv else range(1, 13))
