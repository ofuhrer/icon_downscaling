import numpy as np
import pytest

from hybrid_wind.hicar_exposure import estimate, ratios, sectors, predict


def test_wrap_calm_and_identical_scaling():
    theta = np.arange(16) * np.pi / 8
    u, v = np.cos(theta)[:, None], np.sin(theta)[:, None]
    u[2] = v[2] = 0
    w = np.stack(list(sectors(u, v)))
    np.testing.assert_allclose(w.sum(0), 1)
    np.testing.assert_allclose(w[:, 2], 1 / 8)
    np.testing.assert_allclose(w[[0, 7], 15], 0.5)
    x = np.arange(16.0)[:, None]
    mean, table = ratios(x, x * 2, u, v)
    np.testing.assert_allclose(mean, 2)
    np.testing.assert_allclose(predict(table, x, u, v), 2 * x)
    with pytest.raises(ValueError):
        ratios(x * 0, x, u, v)


def test_excludes_test_quarter_and_margin():
    when = np.arange("2020-01-01T01", "2021-01-01T01", dtype="datetime64[h]")
    x = np.ones((len(when), 1))
    y = x.copy()
    y[when <= np.datetime64("2020-04-08T00")] = 5
    d = dict(ending=when, hicar=y, rea=x)
    a = estimate(d, (x, x), x, 2020, when, x, (x, x))
    i = when <= np.datetime64("2020-04-01T00")
    np.testing.assert_allclose(a["native"][i], 1)
    assert a["native"][~i].max() > 1
    np.testing.assert_allclose(a["coarse"], 1)


def test_anomaly_has_no_effect_outside_support_and_at_coarse_mean():
    from hybrid_wind.hicar_atlas import local_factor

    a = np.array([6.0, 2.0, np.nan, 1.0])
    b = np.array([2.0, 2.0, 0.0, 2.0])
    ok = np.array([True, True, False, True])
    np.testing.assert_array_equal(local_factor(a, b, b, ok), [0.5, 0.0, 0.0, -0.125])
    with pytest.raises(ValueError):
        local_factor(a, b, b, ~ok)


def test_preprojection_rotated_calm_and_variable_endpoint():
    from hybrid_wind.hicar_atlas import replay

    uv = np.array([[[0.0, 0.0], [0.0, 0.0]], [[0.0, 6.0], [0.0, 8.0]]])
    args = [uv, np.zeros(2), np.full((2, 2), 10.0), np.array([1.0, 0.99])]
    np.testing.assert_allclose(replay(*args, np.array([[5.0, 5.0]])), [[0.0, 5 / 0.99]])
    with pytest.raises(ValueError):
        replay(*args, np.zeros((2, 2)))


def test_response_keeps_vector_and_scalar_changes_separate():
    from hybrid_wind.atlas_projection import response

    mask = np.array([[True, False, True]])
    z = np.zeros((1, 3, 3))
    value = np.array([[[2.0, 0.0, 1.0], [10.0, 10.0, 0.0], [0.0, 0.0, 0.0]]])
    np.testing.assert_array_equal(response(mask, z, value), [2, 1, 2, 0.5, 1])
