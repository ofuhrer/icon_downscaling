"""Compare actual domain elevations and surface winds on a shared interior."""

from pathlib import Path
import argparse
import os

import netCDF4 as nc
import numpy as np


def collect(root, dst):
    result = {}
    for km in (32, 48, 64):
        base = root / f"{km}km_200m"
        with nc.Dataset(base / "static/domain_external_swiss_200m.nc") as f:
            for k in ("topo_highres", "topo_blend_weight", "topo_driving"):
                a = np.asarray(f[k][:]).squeeze()
                assert a.shape == (km * 5 + 1, km * 5 + 1) and np.isfinite(a).all()
                result[f"{k}{km}"] = a
        with nc.Dataset(base / "domain.nc") as f:
            for k in ("topo", "x", "y", "lat", "lon"):
                result[f"{k}{km}"] = f[k][:].data
            assert np.all(np.diff(f["x"][:]) == 200)
            core = abs(f["x"][:].data) <= 4000
            a = f["topo"][:].data[core][:, core]
            raw = result[f"topo_highres{km}"][core][:, core]
            np.testing.assert_allclose(a, raw, atol=0.01)
            if km == 32:
                reference = a
            print(km, "max interior elevation difference (m)", abs(a - reference).max())
    tmp = dst.with_suffix(".partial.npz")
    np.savez_compressed(tmp, **result)
    with np.load(tmp) as data:
        assert all(np.array_equal(data[k], v) for k, v in result.items())
    assert not dst.exists()
    os.replace(tmp, dst)
    dst.with_suffix(".ready").touch()


def compare(paths, dst):
    import pandas as pd

    data = {p.stem: dict(np.load(p)) for p in paths}
    ts = np.unique(np.concatenate([d["time"] for d in data.values()]))
    for d in data.values():
        ts = np.intersect1d(ts, d["time"])
    ts = ts[(ts >= 43200) & (ts <= 75600)]
    assert len(ts) > 0
    rows = []
    for ni, (name, a) in enumerate(data.items()):
        for other, b in list(data.items())[ni + 1 :]:
            np.testing.assert_array_equal(a["axis8"], b["axis8"])
            i, j = np.searchsorted(a["time"], ts), np.searchsorted(b["time"], ts)
            u1, v1 = a["u10"][i], a["v10"][i]
            u2, v2 = b["u10"][j], b["v10"][j]
            y, x = np.meshgrid(a["axis8"], a["axis8"], indexing="ij")
            for width in [8000, 2000]:
                keep = (abs(x) <= width / 2) & (abs(y) <= width / 2)
                delta = (np.hypot(u1, v1) - np.hypot(u2, v2))[:, keep]
                vec = np.hypot(u1 - u2, v1 - v2)[:, keep]
                rows.append(
                    dict(
                        first=name,
                        second=other,
                        width_m=width,
                        instants=len(ts),
                        cells=keep.sum(),
                        dz_max=abs(a["surface8"] - b["surface8"])[keep].max(),
                        speed_bias=delta.mean(),
                        speed_mae=abs(delta).mean(),
                        speed_p95=np.quantile(abs(delta), 0.95),
                        vector_mean=vec.mean(),
                        vector_p95=np.quantile(vec, 0.95),
                    )
                )
    pd.DataFrame(rows).to_csv(dst, index=False, float_format="%.6f")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    p.add_argument("paths", nargs="+", type=Path)
    args = p.parse_args()
    if len(args.paths) == 1:
        collect(args.paths[0], args.output)
    else:
        compare(args.paths, args.output)
