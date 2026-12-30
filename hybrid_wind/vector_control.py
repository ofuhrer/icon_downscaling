"""Can a speed correction with unchanged REA-L direction explain vector gains?"""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .score_directions import angle_error


def controls(gp, u, v):
    speed = np.hypot(u, v)
    if not np.isfinite(speed + gp).all() or np.any(gp < 0) or np.any(speed < 1e-6):
        raise ValueError("invalid speed or undefined direction")
    factor = gp / speed
    return {
        "rea": (u, v),
        "gp_speed": (factor * u, factor * v),
        "blend": ((0.75 * factor + 0.25) * u, (0.75 * factor + 0.25) * v),
    }


def compare(name, magnitude, x, y, models):
    valid = np.isfinite(x) & np.isfinite(y)
    windy = valid & (magnitude >= 2.5) & (np.hypot(x, y) > 1e-6)
    for u, v in models.values():
        if not np.isfinite(u + v).all():
            raise ValueError("missing model")
        windy &= np.hypot(u, v) > 1e-6
    for label, (u, v) in models.items():
        err = np.hypot(u - x, v - y)[valid]
        angles = angle_error(u[windy], v[windy], x[windy], y[windy])
        print(
            name,
            label,
            len(err),
            np.round([err.mean(), np.sqrt((err**2).mean())], 4),
            len(angles),
            np.round(angles.mean(), 3) if len(angles) else "none",
        )


def development(folder):
    a = pd.read_csv(folder / "vectors.csv")
    scores = pd.concat(
        [pd.read_csv(folder / f"sites-{h}.csv").assign(hour=h) for h in [313, 986, 4718]]
    )
    f = a.merge(
        scores[["hour", "site", "native_gp", "obs"]], on=["hour", "site"], validate="one_to_one"
    )
    if len(f) != 57 or f.site.nunique() != 19:
        raise ValueError("holdout mismatch")
    np.testing.assert_allclose(f.obs_scalar, f.obs, atol=0.051, rtol=0)
    for name, d in [("all", f), ("ground", f[f.ground_10m]), *f.groupby("hour")]:

        def wind(method):
            return tuple(d[method + "_" + k].to_numpy() for k in "uv")

        models = controls(d.native_gp.to_numpy(), *wind("rea"))
        models.update(hicar=wind("hicar"), hybrid=wind("base_hybrid"))
        compare(name, d.obs_scalar.to_numpy(), *wind("obs"), models)


def opening(obs, path):
    with np.load(obs) as o, np.load(path) as d:
        for key in ["ids", "ending_utc", "coords_sha"]:
            np.testing.assert_array_equal(o[key], d[key])
        v = np.moveaxis(o["measured"], -1, 0)
        for label, mask in [("all", np.ones(len(o["ids"]), bool)), ("ground", o["ground"])]:
            models = controls(*(d[k][:, 0, mask] for k in ["gp", "rea_u", "rea_v"]))
            if "hybrid" in d:
                models["hybrid"] = tuple(d["hybrid_" + k][:, 0, mask] for k in "uv")
            compare(label, *v[:, :, mask], models)


if __name__ == "__main__":
    {"development": development, "opening": opening}[sys.argv[1]](*map(Path, sys.argv[2:]))
