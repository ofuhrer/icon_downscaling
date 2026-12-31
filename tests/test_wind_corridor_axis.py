import numpy as np
import pytest

from hybrid_wind.corridor_axis import reference, augment, subset


def wind(u, v):
    u, v = np.array(u, float)[:, None], np.array(v, float)[:, None]
    return dict(U_10M_AV=u, V_10M_AV=v, U_ml71=-2 * v, V_ml71=2 * u, WSPEED_10M_AV=np.hypot(u, v))


def extra(w, train):
    x = np.zeros((*w["U_ml71"].shape, 11), "f4")
    x[..., 1] = w["WSPEED_10M_AV"]
    return augment(x, w, reference(w, np.array(train)))[:, 0, 11:]


def test_bidirectional_axis_and_excluded_weather():
    w = wind([2, -2, 0, 0, 0.5], [0, 0, 500, 0, 0])
    v = extra(w, [True, True, False, False, False])
    np.testing.assert_allclose(v[:, 0], 2)
    np.testing.assert_allclose(v[:, 1], 0.5)
    np.testing.assert_allclose(v[:, 2], [1, 1, 250, 0, 0.25])
    np.testing.assert_allclose(v[:, 3], 1)
    np.testing.assert_allclose(v[:, 4], [1, 1, -1, 0, 0.25])
    np.testing.assert_allclose(v[:, 5], [-1, -1, 1, 0, -1])


def test_isotropy_rotation_and_energy_weight():
    train = [True, True]
    w = wind([1, 0], [0, 1])
    np.testing.assert_equal(extra(w, train)[:, 3:], 0)
    v = extra(wind([3, 0], [0, 1]), train)
    np.testing.assert_allclose(v[:, 4], [0.8, -0.8])
    rotated = wind([3, -1], [3, 1])
    rotated = {k: a / np.sqrt(2) for k, a in rotated.items()}
    np.testing.assert_allclose(extra(rotated, train), v, atol=1e-6)


def test_incomplete_or_invalid_input():
    w = wind([0, 1, np.nan], [0, 1, 1])
    for train in ([True, False, False], [False] * 3, [True] * 3, [0, 1, 1]):
        with pytest.raises(ValueError):
            reference(w, np.array(train))
    f = subset(w, np.array([False, True, False]), slice(None))
    with pytest.raises(ValueError, match="misaligned wind"):
        augment(np.ones((1, 1, 11)), f, np.ones((2, 4)))
    with pytest.raises(ValueError, match="missing wind"):
        extra(w, [False, True, False])
