import numpy as np
import pytest
from hybrid_wind.solver import Flux, Terrain, Wind, project


def test_projection():
    r = np.random.default_rng(1)
    f = Flux(r.normal(size=(6, 9, 8)), r.normal(size=(6, 10, 7)), r.normal(size=(7, 9, 7)))
    f.z[0] = 0
    dz = r.uniform(15, 75, (6, 9, 7))
    b = project(f, dz, 250)
    np.testing.assert_allclose(b.residual(), 0, atol=1e-11)
    np.testing.assert_array_equal(b.z[0], 0)
    np.testing.assert_array_equal(b.x[:, :, [0, -1]], f.x[:, :, [0, -1]])
    np.testing.assert_array_equal(b.y[:, [0, -1]], f.y[:, [0, -1]])
    twice = project(b, dz, 250)
    for k in "xyz":
        np.testing.assert_allclose(getattr(twice, k), getattr(b, k), atol=1e-11)
    f.z[0] = 0.1
    with pytest.raises(ValueError):
        project(f, dz, 250)


def test_uniform_slope_and_speed_conditioning():
    k, j, i = np.indices((6, 9, 7))
    z = k * 20.0 + i * 50.0
    mesh = Terrain(z, z[:-1] + 10, 250)
    a = np.ones_like(mesh.dz)
    w = Wind(5 * a, 2 * a, a, 1.1 * a)
    out, flux = mesh.balance(w)
    for k in "uvw":
        np.testing.assert_allclose(getattr(out, k), getattr(w, k), atol=1e-12)
    np.testing.assert_allclose(flux.z, 0, atol=1e-12)
    new, flux = mesh.balance(w, 3 * a[0], 0.75)
    assert np.all(np.hypot(*mesh.at10(new)) < np.hypot(*mesh.at10(w)))
    np.testing.assert_allclose(flux.residual(), 0, atol=1e-12)
    with pytest.raises(ValueError):
        mesh.balance(w, a[0] * np.nan, 0.75)


def test_opposing_winds_do_not_cancel_scalar_speed():
    from hybrid_wind.analysis import Domain

    z = np.broadcast_to(np.arange(5)[:, None, None] * 20.0, (5, 7, 9))
    mesh = Terrain(z, z[:-1] + 10, 250)
    d = Domain.__new__(Domain)
    d.mesh = mesh
    a = np.ones_like(mesh.dz)
    d.rotation = (a[0] * 0, a[0])
    left = Wind(3 * a, 4 * a, 0 * a, a)
    right = Wind(-3 * a, -4 * a, 0 * a, a)
    out = d.hour(left, right)
    np.testing.assert_allclose(out["speed"], 5)
    np.testing.assert_allclose(out["u"], 0)
    np.testing.assert_allclose(out["v"], 0)
    with pytest.raises(ValueError):
        d.hour(left, right, np.full((1, 9), 1.0), 0.75)
    with pytest.raises(ValueError):
        d.hour(left, right, np.full((7, 9), np.nan), 0.75)
