import numpy as np
import pytest

from hybrid_wind.scale_terrain import geometry, variants


def test_survey_position_controls_cell_and_axis_order():
    x, y = np.meshgrid(np.arange(100) * 250, np.arange(100) * 250)
    dem = (x + 2 * y).astype(float)
    g = dict(x=x[0], y=y[:, 0], TOPO_TPI_2000M=x, TOPO_TPI_500M=y, TOPO_DEM=dem)
    e, n = np.array([12500, 12500]), np.array([12624.9, 12625.1])
    a, b, c, rays = geometry(g, e, n)
    np.testing.assert_array_equal(a, e)
    np.testing.assert_array_equal(b, [12500, 12750])
    np.testing.assert_array_equal(c, a + 2 * b)
    np.testing.assert_allclose(np.tan(rays[[0, 8]]), [[1, 1], [2, 2]])
    with pytest.raises(ValueError, match="rim"):
        geometry(g, e, n - 6000)
    with pytest.raises(ValueError, match="increasing"):
        geometry(g | dict(y=g["y"][::-1]), e, n)


def test_stepwise_replacement_preserves_weather_and_input():
    x = np.ones((2, 3, 11), dtype="f4")
    orig = x.copy()
    w = {
        k: np.ones((2, 3))
        for k in (
            "WSPEED_10M_AV",
            "WSPEED_ml71",
            "SX_500M_10M",
            "U_10M_AV",
            "V_10M_AV",
            "U_ml71",
            "V_ml71",
        )
    }
    terrain = [np.full(3, k) for k in (3, 4, 5)] + [np.zeros((32, 3))]
    centre = np.full((2, 3), 2.0)
    cases = variants(x, centre, w, terrain)
    np.testing.assert_array_equal(x, orig)
    np.testing.assert_array_equal(cases["gp_only"][..., 1:], orig[..., 1:])
    np.testing.assert_array_equal(cases["gp_only"][..., 0], centre)
    np.testing.assert_array_equal(cases["cell"][0, 0], [2, 1, 3, 4, 5, 1, 0, 0, 0, 0, 1])
    with pytest.raises(ValueError, match="misaligned"):
        variants(x, centre.T, w, terrain)
    with pytest.raises(AssertionError):
        variants(x, centre, w | dict(WSPEED_10M_AV=centre), terrain)
