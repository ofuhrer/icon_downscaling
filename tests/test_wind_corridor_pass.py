import numpy as np
import pytest
from hybrid_wind.corridor_pass import opposite, relief


def test_two_low_opposing_exits_and_one_sided_valley():
    rise = np.full((32, 2), 300.0)
    rise[1, :] = -50
    rise[17, :] = [-20, 100]
    expected = [[-20, 30, 335], [100, 150, 275]]
    for shift in (0, 9, 16, 30):
        np.testing.assert_equal(opposite(np.roll(rise, shift, axis=0)), expected)


def test_flat_land_saddle_and_unavailable_outer_dem():
    x, y = np.meshgrid(np.arange(-40, 41, dtype=float), np.arange(-40, 41, dtype=float))
    center = np.array([40.0])
    np.testing.assert_equal(relief(x * 0, center, center), np.zeros((1, 6)))
    saddle = relief(x * x - y * y, center, center)
    assert (saddle[:, ::3] < 0).all() and (saddle[:, 2::3] > 0).all()
    np.testing.assert_allclose(relief(y * y - x * x, center, center), saddle, atol=1e-5)
    with pytest.raises(ValueError):
        relief(y * y, center, np.array([30.0]))


def test_neighbours_use_training_scale_and_fixed_weather_band():
    from hybrid_wind.pass_support import nearest, reports

    a = np.array([[0, 100], [1, 0], [2, 200], [3, 300.0]])
    b = np.array([[0, 90.0]])
    np.testing.assert_equal(nearest(a, b, 2), [[0, 1]])
    np.testing.assert_equal(nearest(a * np.array([1000, 1]), b * np.array([1000, 1]), 2), [[0, 1]])
    with pytest.raises(ValueError, match="constant"):
        nearest(a * 0, b, 2)
    z = np.zeros((6, 1, 11))
    z[:, 0, 1] = [6, 8, 10, 9, 7, 5]
    z[4, 0, 0] = np.nan
    result = reports(z, np.array([8, 9, 11, np.nan, 10, 2])[:, None])
    assert [result[k][0] for k in ("n", "strong", "support", "events", "raw", "speed")] == [
        4,
        2,
        2,
        1,
        7,
        8.5,
    ]


def test_weather_bins_observe_lower_edges_and_keep_missing_support():
    from hybrid_wind.pass_support import reports

    z = np.zeros((5, 2, 11))
    z[:, 0, 1] = [6, 6.9, 7, 8, 9]
    y = np.full((5, 2), 9.0)
    with np.errstate(all="raise"):
        result = reports(z, y)
    assert [result[f"strong_{i}"][0] for i in range(6, 10)] == [2, 1, 1, 1]
    assert result["support"][1] == 0 and np.isnan(result["speed"][1])
