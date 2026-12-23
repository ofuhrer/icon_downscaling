"""Gaudergrat RHI relative profiles. These are radial velocities, not 10 m speeds."""

import zipfile
from pathlib import Path
import json
import numpy as np
import netCDF4 as nc
import pandas as pd
import os
import warnings

out = Path(os.environ["OUT"])


def read():
    scans = []
    with zipfile.ZipFile("RHI.zip") as z:
        for f in z.namelist():
            with nc.Dataset("r", memory=z.read(f)) as d:
                ts = pd.Timestamp(d["time"].units.split("since ")[1])
                assert d.Timezone == "UTC+1" and d["time"][0] == 0
                scans.append((ts, d["rad_vel"][:].data, d["snr"][:].data, d["mask"][:].data))
                x, h = d["dists"][0].data, d["z"][:, 0].data
    times, v, s, m = map(np.stack, zip(*scans))
    assert len(np.unique(times)) == len(times)
    return x, h, times, v, s, m


def check():
    x, h, t, v, s, m = read()
    geo = json.load(open("profile.json"))
    alt = np.interp(x, [p["dist"] - 2470 for p in geo], [p["alts"]["DTM2"] for p in geo])
    assert x[(x > 500) & (x < 1100)][np.argmax(alt[(x > 500) & (x < 1100)])] == 800

    def gate(a, z0, z1, threshold):
        sel = np.where((x >= a - 60.01) & (x < a + 59.99))[0]
        r = v[:, z0:z1, sel]
        keep = (m[:, z0:z1, sel] == 1) & (s[:, z0:z1, sel] > threshold) & (np.abs(r) < 12)
        cells = np.where(keep, r, np.nan).reshape(len(r), -1)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            med = np.nanmedian(cells, axis=1)
            error = abs(cells - med[:, None])
            med[(np.sum(error < 1.25, axis=1) < 5) | (np.nanmedian(error, axis=1) > 0.8)] = np.nan
        return med

    rows = []
    for z, threshold in [(1, 1), (0, 1), (2, 1), (1, 1.0000005)]:
        u = gate(800, 5, 9, threshold)
        for side in [-1, 1]:
            ranges = np.array([500, 680, 800, 920, 1100])
            b = np.stack([gate(r, z, z + 3, threshold) for r in ranges], axis=1)
            keep = (side * u >= 1) & np.isfinite(b).all(1)
            print(z, threshold, side, keep.sum(), np.round(np.mean(side * b[keep], axis=0), 2))
            for r, col in zip(ranges, b.T):
                rows.append(
                    dict(
                        height=h[z + 1],
                        snr_above=threshold,
                        radial_sign=side,
                        scans=keep.sum(),
                        days=len(set(t[i].date() for i in np.where(keep)[0])),
                        offset=r - 800,
                        terrain=np.interp(r, x, alt),
                        median=np.median(side * col[keep]),
                        mean=np.mean(side * col[keep]),
                    )
                )
    pd.DataFrame(rows).to_csv(out / "gaudergrat.csv", index=False, float_format="%.7f")


if __name__ == "__main__":
    check()
