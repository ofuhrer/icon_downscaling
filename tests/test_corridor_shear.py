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
