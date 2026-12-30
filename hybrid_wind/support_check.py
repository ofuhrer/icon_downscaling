"""Separate point versus gridded REA-L and GP contributions to case scores."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd

from .operational import locate
from .score_pair import spatial_difference


def compare(source, grid, withheld, table):
    a = np.load(source / "annual-target.npz")
    g = np.load(source / "grid.npz")
    ml = np.load(withheld)
    f = np.load(grid)
    d = pd.read_csv(table)
    h = int(f["hour"])
    if h != ml["hour"] or h != a["t"][h - 1]:
        raise ValueError("wrong forecast hour")
    for k in ["x", "y"]:
        np.testing.assert_array_equal(ml[k], f[k])
    np.testing.assert_array_equal(a["ids"], ml["excluded"])
    np.testing.assert_array_equal(g["sites"], ml["excluded"])
    mask = (a["smn"] | a["spn"]).astype(bool) & np.isfinite(a["obs"][h - 1])
    np.testing.assert_array_equal(d.site, a["ids"][mask])
    obs = a["obs"][h - 1, mask]
    raw = a["rea"][h - 1, mask]
    np.testing.assert_allclose(d.obs, obs, rtol=1e-6)
    np.testing.assert_allclose(d.rea, raw, rtol=1e-6)
    e, n = g["sx"][mask], g["sy"][mask]
    x, _ = locate(f["x"], e)
    y, _ = locate(f["y"], n)
    gp = ml["speed"][y, x]
    np.testing.assert_allclose(gp, d.native_gp, rtol=1e-6)
    parent = f["NWP_WSPEED_10M_AV"]
    if parent.shape != (len(f["y"]) // 4, len(f["x"]) // 4):
        raise ValueError("expected repeated 1 km REA-L predictor")
    cell = parent[y // 4, x // 4]
    prefix = "lv95_" if "lv95_hybrid" in d else ""
    hy = d[prefix + "hybrid"].to_numpy()
    diag = d[prefix + "diagnostic"].to_numpy()
    methods = {
        "station_gp_station_rea": d.cheap.to_numpy(),
        "grid_gp_station_rea": d.native_cheap.to_numpy(),
        "grid_gp_grid_rea": 0.75 * gp + 0.25 * cell,
        "grid_gp_diagnostic": 0.75 * gp + 0.25 * diag,
        "station_gp_diagnostic": 0.75 * d.station_gp.to_numpy() + 0.25 * diag,
        "hybrid": hy,
    }
    out = []
    for name, v in methods.items():
        error = abs(v - obs)
        out.append(
            dict(
                hour=h,
                method=name,
                mae=error.mean(),
                tpi_high=error[d.tpi > 50].mean(),
                tpi_low=error[d.tpi < -50].mean(),
                bias=(v - obs).mean(),
                **spatial_difference(e, n, obs, hy, v),
            )
        )
    p = pd.DataFrame(out)
    print(
        p[
            ["hour", "method", "mae", "tpi_high", "tpi_low", "bias", "mae_change", "low", "high"]
        ].round(3)
    )
    p.to_csv("support.csv", index=False, mode="x")


if __name__ == "__main__":
    compare(*(Path(v) for v in sys.argv[1:]))
