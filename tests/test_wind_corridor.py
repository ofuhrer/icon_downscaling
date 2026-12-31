import numpy as np
import pytest

from hybrid_wind.corridor import horizon, relative, predictors, features
from hybrid_wind.flow_inputs import FIELDS


def test_channel_reversing_and_turning_wind():
    # East-west trough. Cross-valley views should lie above both along-valley views.
    y, x = np.indices((41, 41))
    mid = np.array([20.0])
    view = horizon(100 * abs(y - 20), mid, mid)
    u = np.array([[3.0], [-3.0], [0.0], [0.0]])
    v = np.array([[0.0], [0.0], [3.0], [0.0]])
    openness, asymmetry = relative(view, u, v)
    np.testing.assert_allclose(
        openness.ravel(), np.arctan(0.4) * np.array([1.0, 1.0, -1.0, 0.0]), atol=1e-12
    )
    np.testing.assert_allclose(asymmetry, 0, atol=1e-12)
    slope = horizon(50 * x, mid, mid)
    _, asymmetry = relative(slope, u, v)
    np.testing.assert_allclose(
        asymmetry.ravel(), 2 * np.arctan(0.2) * np.array([-1.0, 1.0, 0.0, 0.0]), atol=1e-12
    )
    with pytest.raises(ValueError):
        horizon(50 * x, np.array([3.0]), mid)


def test_features_use_no_station_identity_and_scalar_blind_to_rotation():
    y, x = np.indices((41, 41))
    mid = np.array([20.0, 20.0])
    table = horizon(50 * abs(y - 20), mid, mid)
    u = np.array([[0.0, 1.0], [1.0, 0.0]])
    f = {k: np.ones_like(u) for k in FIELDS}

    def values(direction):
        return features(
            np.ones_like(u),
            dict(f, U_10M_AV=direction, V_10M_AV=1 - direction),
            mid,
            mid,
            mid,
            table,
        )

    a, b = values(u), values(1 - u)
    np.testing.assert_array_equal(a, b[:, ::-1])
    for k in ("scalar", "aloft"):
        np.testing.assert_array_equal(predictors(a, k), predictors(b, k))
    assert np.any(predictors(a, "directional") != predictors(b, "directional"))
    with pytest.raises(ValueError):
        relative(table, u[:, :1], u)


def test_buffer_applies_to_every_target():
    from hybrid_wind.corridor_buffer import distant

    xy = np.array([[0.0, 0.0], [10000.0, 0.0], [10000.0, 20000.0]])
    target = np.array([[0.0, 0.0], [10000.0, 20001.0]])
    np.testing.assert_array_equal(distant(xy, target), [False, True, False])
    with pytest.raises(ValueError):
        distant(xy, target * float("nan"))


def test_portable_tree():
    from hybrid_wind.corridor_trees import evaluate

    trees = np.zeros((48, 13, 6))
    trees[:, 0, 4] = 1
    trees[0, 0] = [2, 5.0, 1, 2, 0, 0]
    trees[0, 1] = [0, 0, 0, 0, 1, -3.0]
    trees[0, 2] = [0, 0, 0, 0, 1, 0.125]
    model = np.array([0.25]), trees
    x = np.ones((1, 2, 11))
    x[0, :, 2] = [5.0, 5.1]
    np.testing.assert_array_equal(evaluate(model, x), [[0.0, 1.375]])
    trees[0, 0, 2] = 0
    with pytest.raises(ValueError):
        evaluate(model, x)


def test_grid_rim_and_station_match():
    from hybrid_wind.corridor_grid import angles, selected

    j, i, w = selected((96, 100))
    assert np.all((w > 0) & (w <= 1))
    np.testing.assert_array_equal(w == 1, (j >= 40) & (j < 56) & (i >= 40) & (i < 60))
    dem = np.random.default_rng(3).normal(size=(96, 100)).astype("f4")
    take = np.array([4, 52, 490, 766])
    np.testing.assert_array_equal(angles(dem, j, i)[:, take], horizon(dem, i[take], j[take]))


def test_weather_boundaries():
    from hybrid_wind.corridor_domain import adjacent

    keep = np.ones((8, 8), bool)
    a = np.zeros(keep.shape)
    b = a.copy()
    b[:, 4:] = 2.0
    np.testing.assert_array_equal(adjacent(keep, a, b), [[96, 0, 0, 0, 0], [16, 0, 16, 0, 8]])
    keep[:, 3] = False
    assert adjacent(keep, a, b)[1, 2] == 0
