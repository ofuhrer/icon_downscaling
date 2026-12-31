import numpy as np
import pytest
from hybrid_wind.surface_fetch import sample_cover, upwind, weights


def test_fetch_from_source_not_destination():
    xx, yy = np.meshgrid(np.arange(-10, 11) * 200, np.arange(-10, 11) * 200)
    coords = np.column_stack([xx.ravel(), yy.ravel()])
    surf = np.zeros((len(coords), 4))
    surf[:, 0] = coords[:, 0] < 0
    surf[:, 1] = coords[:, 0] > 0
    table = sample_cover(coords, surf, np.zeros((1, 2)))
    u = np.array([[1.0], [-1.0], [0.0], [0.5]])
    out = upwind(table, u, np.zeros_like(u))
    np.testing.assert_allclose(out[:2, 0, :2], np.eye(2), atol=1e-6)
    np.testing.assert_allclose(out[2], table[:, 1])
    np.testing.assert_allclose(out[3], (out[0] + out[2]) / 2)
    np.testing.assert_allclose(weights(coords).sum(1), 1)
    with pytest.raises(ValueError, match="incomplete"):
        sample_cover(coords, surf, np.array([[1200, 0]]))


def test_constant_and_sector_wrap():
    a = np.arange(16) * np.pi / 8
    coords = np.vstack([[[0.0, 0.0]], np.column_stack([np.cos(a), np.sin(a)]) * 1000])
    w = weights(coords)
    table = (w @ np.ones((len(coords), 4)) * 0.2)[None, :, :]
    u = np.array([[-2.0], [-2.0]])
    v = np.array([[0.01], [-0.01]])
    np.testing.assert_allclose(upwind(table, u, v), 0.2)
    table[0, 2, 0] = 0.9
    f = upwind(table, u, v)
    np.testing.assert_allclose(f[0], f[1])
    assert f[0, 0, 0] > 0.88
    with pytest.raises(ValueError):
        upwind(table, u, v[:1])
