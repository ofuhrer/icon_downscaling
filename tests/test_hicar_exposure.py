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
