"""Check beam direction and vertical staggering on the native grid."""

import numpy as np
import pandas as pd

from native_flow import component, unit


def test_native_staggered_levels_and_bounds():
    edges = np.array([100, 120, 160, 210], dtype=float)[:, None]
    centers = (edges[1:] + edges[:-1]) / 2
    d = dict(HHL=edges, U=centers, V=2 * centers, W=-3 * edges)
    z = np.array([111.0, 125.0, 159.0, 105.0, 190.0])
    basis = np.eye(3)[[0, 1, 2, 0, 1]]
    r = component(d, 0, z, basis)
    np.testing.assert_allclose(r[:3], [111, 250, -477])
    assert np.isnan(r[3:]).all()


def test_native_radial_uses_true_north():
    s = np.sqrt(0.75) * 800
    df = pd.DataFrame(
        dict(
            e=[2779824.0] * 2,
            n=[1192219.0] * 2,
            z=[2306.0, 2506.0],
            e0=[2779824.0 + s] * 2,
            n0=[1191819.0] * 2,
            z0=[2306.0] * 2,
        )
    )
    rays = unit(df)
    np.testing.assert_allclose(np.linalg.norm(rays, axis=1), 1.0)
    az = np.rad2deg(np.arctan2(rays[:, 0], rays[:, 1])) % 360
    np.testing.assert_allclose(az, 301.73, atol=0.02)
    np.testing.assert_allclose(rays[:, 2], [0, 200 / np.hypot(800, 200)], atol=0.0001)
