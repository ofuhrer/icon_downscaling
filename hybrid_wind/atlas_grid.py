"""Map the HICAR speed anomaly without the local statistical analysis dependencies."""

import numpy as np
from scipy.ndimage import map_coordinates

from .boundary import GRID
from .operational import locate
from .produce import digest

ATLAS = "141b495570cb21b2f23e0e9b93077a3521b3d6d3b7bb7243f966c66aff1fe799"
NATIVE = "f07594884244404990fc007bec32f897ff24808b9229c9a4f4cd24a3543853e3"
REA_ATLAS = "eeec1c7bf6459a9bc462e1fbf8f48959b4f310dd26383645b392d13ee3cf1b7b"


def local_factor(native, background, reference, valid):
    """Quarter-weight HICAR anomaly per unit of REA-L speed. No fill beyond support."""
    if (
        native.shape != background.shape
        or native.shape != reference.shape
        or valid.shape != native.shape
        or valid.dtype != bool
        or not np.isfinite((native + background + reference)[valid]).all()
        or (reference[valid] <= 0).any()
        or (native[valid] < 0).any()
        or (background[valid] < 0).any()
    ):
        raise ValueError("invalid annual support")
    result = np.zeros_like(native, dtype=float)
    result[valid] = 0.25 * (native[valid] - background[valid]) / reference[valid]
    return result


def atlas_grid(root, ids):
    for stem, sha in [
        ("grid", GRID),
        ("atlasH", ATLAS),
        ("atlasR", REA_ATLAS),
        ("annualH", NATIVE),
    ]:
        if digest(root / (stem + ".npz")) != sha:
            raise ValueError("unverified annual climate")
    with (
        np.load(root / "grid.npz") as g,
        np.load(root / "atlasH.npz") as a,
        np.load(root / "atlasR.npz") as b,
        np.load(root / "annualH.npz") as d,
    ):
        swiss, ch = g["swiss"], g["ch"]
        x, y = g["e"], np.sort(g["n"])
        np.testing.assert_array_equal(g["x"][0], x[::4] + 375)
        np.testing.assert_array_equal(g["y"][:, 0], y[::4] + 375)
        rows, cols = np.where(swiss)
        coords = np.stack(((rows - 1.5) / 4, (cols - 1.5) / 4))

        def expand(values):
            data = np.zeros(ch.shape)
            data[ch] = values
            return map_coordinates(data, coords, order=1, mode="constant", cval=0)

        support = expand(np.ones(ch.sum()))
        native = np.full(g["interior"].shape, np.nan)
        native[g["interior"]] = a["annual"][0]
        values = native.ravel()[g["match"]]
        ok = np.isfinite(values) & (support > 0)
        denom = np.where(ok, support, 1)
        factors = local_factor(
            values, expand(a["regional"][0]) / denom, expand(b["regional"][0]) / denom, ok
        )
        use = np.isin(g["sites"], ids)
        np.testing.assert_array_equal(g["sites"][use], ids)
        # Independently reconcile the native and coarse climate against the 8,784-hour archive.
        idx = g["loc"][0, use]
        target = native.ravel()[idx]
        valid = np.isfinite(target)
        np.testing.assert_allclose(
            target[valid], d["station"][:, 0, use][:, valid].mean(0, dtype=float), atol=1e-6, rtol=0
        )
        e, n = g["sx"][use], g["sy"][use]
        near = np.argmin((g["x"][ch, None] - e) ** 2 + (g["y"][ch, None] - n) ** 2, axis=0)
        np.testing.assert_allclose(
            a["regional"][0, near], a["sites"][:, use].mean(0, dtype=float), atol=1e-6, rtol=0
        )
        j, i = locate(y, n)[0], locate(x, e)[0]
        field = np.zeros(swiss.shape)
        field[swiss] = factors
        mask = np.zeros_like(swiss)
        mask[swiss] = ok
        print(
            "Swiss cells, supported, reference masts, active masts",
            len(ok),
            ok.sum(),
            valid.sum(),
            mask[j, i].sum(),
        )
        print("factor quantiles", np.quantile(factors[ok], [0, 0.01, 0.5, 0.99, 1]))
        return e, n, field, mask, j, i
