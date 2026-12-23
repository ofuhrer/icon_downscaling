"""Check co-located hourly winds on and around the annual maximum."""

import numpy as np
import netCDF4 as nc
from datetime import timedelta
from extract import D, YEAR, hfile, SPEED, WMAX, chunk, G, REA, publish, M


def run():
    g = np.load(D / "grid.npz")
    h = np.load(D / "annualH.npz")
    peaks = h["peaks"]
    r, c = np.unravel_index(np.argmax(np.where(g["interior"], peaks, -np.inf)), peaks.shape)
    hr = int(h["centres"][r, c])
    dt = YEAR + timedelta(hours=hr - 1)
    s = 4 + (dt.day - 1) * 2 + dt.hour // 12
    window = slice(r - 10, r + 11), slice(c - 10, c + 11)
    levels = []
    for j in range(s - 3, s + 3):
        with nc.Dataset(hfile(dt.strftime("%Y-%m"), j)) as f:
            assert f.getncattr("wind.Sx") == "T"
            times = np.rint((f["time"][:] - nc.date2num(YEAR, f["time"].units)) * 24).astype(int)
            for k, t in enumerate(times):
                patch = f[SPEED][k, window[0], window[1]].filled(np.nan)
                spd = f["wind_speed_agl_mean_1h"][k, :, r, c]
                u = np.r_[f["u10m_mean_1h"][k, r, c], f["u_agl_mean_1h"][k, :, r, c]]
                v = np.r_[f["v10m_mean_1h"][k, r, c], f["v_agl_mean_1h"][k, :, r, c]]
                levels.append(
                    [
                        t,
                        patch[10, 10],
                        f[WMAX][k, r, c].item(),
                        np.nanmedian(patch[9:12, 9:12]),
                        np.nanmedian(patch),
                        *spd,
                        *u,
                        *v,
                    ]
                )
                if t == hr:
                    publish(
                        "peak_patch",
                        terrain=g["topo"][window],
                        speed=patch,
                        u=f["u10m_mean_1h"][k, window[0], window[1]].data,
                        v=f["v10m_mean_1h"][k, window[0], window[1]].data,
                    )
    z = np.array(levels, dtype=float)
    x = int((g["a"][r, c] - 2474000) // 250)
    y = int((g["b"][r, c] - 1059000) // 250)
    mlpath = next(M.glob(f"WmeanH_ch01r.swiss.lv95_{dt:%Y%m}*.nc"))
    with nc.Dataset(mlpath) as f:
        labels = f["time"][:] - nc.date2num(YEAR, f["time"].units)
        k = np.flatnonzero(labels == z[0, 0])[0]
        assert np.array_equal(labels[k : k + len(z)], z[:, 0])
        ml = f["WmeanH"][k : k + len(z), y if f["N"][0] < f["N"][-1] else -1 - y, x]
    rea = np.zeros(len(z))
    days, offs = np.divmod(z[:, 0].astype(int) + 87648, 24)
    for day in np.unique(days):
        rea[days == day] = chunk(G, REA, day)[offs[days == day], y, x]
    publish("profile", z=z, ml=ml, rea=rea)
    i = np.flatnonzero(z[:, 0] == hr)[0]
    print("peak", z[i], ml[i], rea[i])
    print("series", len(z), z[:, 1].min(), z[:, 1].max(), np.corrcoef(rea, z[:, 1])[0, 1])


if __name__ == "__main__":
    run()
