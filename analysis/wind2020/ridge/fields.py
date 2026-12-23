"""Sample the existing annual H/M/R archive on the CPU partition by month."""

from datetime import datetime
import os
import json
import sys
from pathlib import Path
import numpy as np
import netCDF4 as nc
from extract import D, G, hfile, chunk, hours, YEAR, publish


def run(month, pilot):
    root = Path(os.environ["SEK_TILES"])
    points = np.load(D / "locs.npz")
    g = np.load(root / "grid.npz")
    rows = {}
    for tag in "HMR":
        ref = "M" if tag == "R" else tag
        mask = g["interior" if tag == "H" else "swiss"]
        ids = points[ref]
        assert np.array_equal(np.flatnonzero(mask)[ids], points[ref + "flat"])
        assert (root / f"{tag}{month:02}.ready").exists()
        offset = 0
        for j in range(24):
            v = np.load(root / f"{tag}{month:02}-{j:02}.npy", mmap_mode="r")
            if not j:
                rows[tag] = np.empty((v.shape[1], len(ids)), np.float32)
            sel = (ids >= offset) & (ids < offset + len(v))
            rows[tag][:, sel] = v[ids[sel] - offset].T
            offset += len(v)
        assert offset == mask.sum()
    first = (datetime(2020, month, 1) - YEAR).days * 24 + 1
    stop = first + (12 if pilot else len(rows["H"]))
    for label in "HMR":
        rows[label] = rows[label][: stop - first]
    for label in ("HU", "HV", "RU", "RV"):
        rows[label] = np.empty_like(rows["H"])
    for i in range(0, stop - first, 12):
        path = hfile(f"2020-{month:02}", 4 + i // 12)
        assert json.loads(path.with_name("segment.json").read_text())["hicar_commit"].startswith(
            "0294a983"
        )
        with nc.Dataset(path) as f:
            assert np.array_equal(
                hours(f["time"][:], f["time"].units), np.arange(first + i, first + i + 12)
            )
            for comp in "uv":
                v = f[comp + "10m_mean_1h"]
                v.set_auto_maskandscale(False)
                raw = v[:].reshape(12, -1)[:, points["Hflat"]]
                assert not np.any(raw == getattr(v, "_FillValue", -999999))
                rows["H" + comp.upper()][i : i + 12] = (
                    raw.astype("f4") * v.scale_factor + v.add_offset
                )
                if pilot:
                    print(comp, v.shape, v.scale_factor, v.add_offset)
    day, hour = np.divmod(np.arange(first, stop) + 87648, 24)
    reverse = chunk(G, "y")[0] > chunk(G, "y")[-1]
    for d in np.unique(day):
        sel = day == d
        for comp in "UV":
            v = chunk(G, "NWP_" + comp + "_10M_AV", d)
            if reverse:
                v = v[:, ::-1]
            rows["R" + comp][sel] = v.reshape(24, -1)[:, points["Mflat"]][hour[sel]]
    assert all(np.isfinite(v).all() for v in rows.values())
    err = np.abs(np.hypot(rows["RU"], rows["RV"]) - rows["R"]).max()
    print(
        "month",
        month,
        "n",
        stop - first,
        "REA-L magnitude error",
        err,
        "speed",
        [(k, v.min(), v.max()) for k, v in rows.items()],
        flush=True,
    )
    assert err < 0.02
    assert (np.hypot(rows["HU"], rows["HV"]) - rows["H"]).max() < 0.05
    publish(("pilot" if pilot else "month") + f"{month:02}", t=np.arange(first, stop), **rows)


if __name__ == "__main__":
    run(int(sys.argv[1]), "pilot" in sys.argv)
