"""Compare a terrain-height perturbation on identical 2020 withheld sites."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from .operational import locate
from .score_pair import spatial_difference
from .shear import CASES


def score(source, table, study):
    a = np.load(source / "annual-target.npz")
    g = np.load(source / "grid.npz")
    z = np.load(study)
    h = int(z["hour"])
    _, _, gsha, _, msha = CASES[h]
    if z["grid_sha"] != gsha or z["ml_sha"] != msha or h != a["t"][h - 1]:
        raise ValueError("mismatched experiment")
    np.testing.assert_array_equal(z["excluded"], a["ids"])
    np.testing.assert_array_equal(g["sites"], a["ids"])
    d = pd.read_csv(table)
    subset = (a["smn"] | a["spn"]).astype(bool)
    np.testing.assert_array_equal(d.site, a["ids"][subset])
    np.testing.assert_allclose(d.obs, a["obs"][h - 1, subset], atol=1e-5)
    e, n = g["sx"][subset], g["sy"][subset]
    x, _ = locate(z["x"], e)
    y, _ = locate(z["y"], n)
    if np.hypot(e - z["x"][x], n - z["y"][y]).max() > 177:
        raise ValueError("outside study grid")
    prefix = "lv95_" if h == 313 else ""
    data = d[["site", "obs", "tpi", "native_gp", "cheap", "hicar"]].copy()
    for k in ("rise", "z0", "gain", "base_raw", "shear_raw"):
        data[k] = z[k][y, x]
    for kind in ("diagnostic", "hybrid"):
        for name in ("base", "shear"):
            label = name + "_" + kind
            if not 0 <= z[label + "_max_flux_error"] <= 1e-8:
                raise ValueError("flux residual")
            s, u, v = (z[label + "_" + k] for k in ("speed", "u", "v"))
            if not np.isfinite(s + u + v).all() or not np.all(s + 2e-5 >= np.hypot(u, v)):
                raise ValueError("invalid vectors")
            for var, field in [("", s), ("_u", u), ("_v", v)]:
                data[label + var] = field[y, x]
                if name == "base":
                    np.testing.assert_allclose(
                        data[label + var], d[prefix + kind + var], rtol=0, atol=2e-5
                    )
    obs = data.obs.to_numpy()
    rows = []
    for group, mask in [
        ("all", np.ones(len(d), dtype=bool)),
        ("high", d.tpi > 50),
        ("low", d.tpi < -50),
        ("strong", obs > 8),
        ("raised", data.rise > 100),
    ]:
        if not np.any(mask):
            continue
        for method in ("raw", "diagnostic", "hybrid"):
            old = data["base_" + method].to_numpy()[mask]
            new = data["shear_" + method].to_numpy()[mask]
            truth = obs[mask]
            rows.append(
                dict(
                    hour=h,
                    group=group,
                    n=len(old),
                    method=method,
                    obs=truth.mean(),
                    rise=data.rise[mask].mean(),
                    gain=data.gain[mask].mean(),
                    before=old.mean(),
                    after=new.mean(),
                    base_mae=abs(old - truth).mean(),
                    shear_mae=abs(new - truth).mean(),
                    **(spatial_difference(e, n, obs, new, old) if group == "all" else {}),
                )
            )
    frame = pd.DataFrame(rows)
    print(frame.round(3).to_string(index=False))
    data.to_csv(f"sites-{h}.csv", index=False, mode="x")
    frame.to_csv(f"scores-{h}.csv", index=False, mode="x")


if __name__ == "__main__":
    score(*(Path(s) for s in sys.argv[1:]))
