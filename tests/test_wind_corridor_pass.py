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
