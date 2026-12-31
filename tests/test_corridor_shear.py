import numpy as np
import pytest

from hybrid_wind.corridor_shear import shear


def test_two_level_contrast_orientation_and_calm_damping():
    when = np.arange(2)
    u = np.array([[4, 4, 4], [0, 0.5, 0]], float)
    v = np.zeros_like(u)
    a = np.array([[8, 0, -4], [0, 0.5, 0]], float)
    b = np.array([[0, -3, 0], [0, 0, 4]], float)

    def trial(u, v, a, b):
        return shear(when, dict(U_10M_AV=u, V_10M_AV=v, U_ml71=a, V_ml71=b))

    result = trial(u, v, a, b)
    np.testing.assert_allclose(result[0], [[4, -1 / 3, 1, 0], [5, 1 / 7, 0, -1], [8, 0, -1, 0]])
    np.testing.assert_allclose(result[1], [[0, 0, 0, 0], [0, 0, 0.25, 0], [4, -1, 0, 0]])
    np.testing.assert_array_equal(result, trial(-v, u, -b, a))
    with pytest.raises(ValueError):
        trial(u, v, a, b[:, :1])
    a[0, 0] = np.nan
    with pytest.raises(ValueError):
        trial(u, v, a, b)


def test_release_is_bounded_tapers_and_never_uses_observations():
    from hybrid_wind.valley_flow import alternatives

    u = np.array([[10.0, 10.0, 10.0, 10.0, 10.0, 6.0, 4.0, 10.0]])
    a = np.array([[9.0, 20.0, -10.0, 10.0, 10.0, 6.0, 4.0, 10.0]])
    v = np.zeros_like(u)
    center = np.full_like(u, 2.0)
    center[0, -1] = 12
    tpi = np.array([-51.0, -51.0, -51.0, -25.0, 0.0, -51.0, -51.0, -51.0])
    out, _, _ = alternatives(center, u, tpi, u, v, a, v)
    np.testing.assert_allclose(out["coherent"], [[10, 2, 2, 6, 2, 4, 2, 12]])
    np.testing.assert_allclose(out["remainder"], [[2, 10, 10, 2, 2, 2, 2, 12]])
    np.testing.assert_allclose(out["coherent"] + out["remainder"], out["unrestricted"] + center)
    with pytest.raises(ValueError):
        alternatives(center, u, tpi[1:], u, v, a, v)
