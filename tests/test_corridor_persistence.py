import numpy as np
import pytest
from hybrid_wind.corridor_persistence import history


def test_trailing_window_resets_on_gaps_and_never_uses_future():
    t = np.array([1, 2, 3, 4, 5, 6, 7, 10, 11], dtype="datetime64[h]")
    u = np.array([10] + [2] * 6 + [-4, 4], float)[:, None]
    zero = np.zeros_like(u)
    w = dict(U_10M_AV=u, V_10M_AV=zero, U_ml71=zero, V_ml71=zero)
    a = history(t, w)
    np.testing.assert_allclose(a[:, 0, 0], [10, 6, 14 / 3, 4, 18 / 5, 20 / 6, 2, 4, 4])
    np.testing.assert_allclose(a[:, 0, 1], [1] * 8 + [0])
    assert not a[..., 2:].any()
    np.testing.assert_array_equal(a[:6], history(t[:6], {k: v[:6] for k, v in w.items()}))
    with pytest.raises(ValueError):
        history(t[::-1], w)
    u[0, 0] = np.nan
    with pytest.raises(ValueError):
        history(t, w)
