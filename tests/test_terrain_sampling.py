import numpy as np
import pytest

from hybrid_wind.terrain_sampling import ratio, sample_at_masts


def test_static_reference_is_ratio_of_means_including_calm_hours():
    a = np.array([[0.0, 1], [3, 2]])
    b = np.array([[0.0, 2], [1, 3]])
    static = ratio(a, b, fixed=True)
    np.testing.assert_allclose(static, [2, 2 / 3])
    wind = np.tile([5.0, 3.0, -4.0], (2, 2, 1))
    result = sample_at_masts(wind, static, a, b)
    np.testing.assert_allclose(result["fixed"][:, 0], [[10, 6, -8]] * 2)
    np.testing.assert_array_equal(result["hourly"][0, 0], wind[0, 0])
    for v in result.values():
        np.testing.assert_allclose(np.hypot(v[..., 1], v[..., 2]), v[..., 0])
        np.testing.assert_allclose(np.arctan2(v[..., 2], v[..., 1]), np.arctan2(-4, 3))


def test_missing_weather_misaligned_cells_and_empty_references():
    a = np.ones((2, 3))
    for b in (a.T, a * np.nan, -a, a[:0]):
        with pytest.raises(ValueError):
            ratio(a, b, fixed=True)
    with pytest.raises(ValueError):
        ratio(a[:0], a[:0], fixed=True)
    with pytest.raises(ValueError):
        sample_at_masts(np.ones((2, 3, 3)), np.ones(2), a, a)


def test_packed_cell_and_vector_copy_have_identical_ratios():
    cell = np.array([[1.9999999]], dtype="f4")
    point = np.ones((1, 1))
    np.testing.assert_array_equal(
        ratio(point, cell, fixed=False), ratio(point, cell.astype(float), fixed=False)
    )


def test_mast_limits_scale_endpoints_and_use_observed_threshold():
    from hybrid_wind.terrain_sampling import limits

    s = dict(
        obs=np.array([[9.0, 8.0], [np.nan, 1.0]]),
        lower=np.ones((2, 2)),
        upper=np.full((2, 2), 8.0),
        projected=np.full((2, 2, 3), 4.0),
    )
    groups = {"all": np.array([True, True])}
    factors = {
        "cell": np.ones(2),
        "fixed": np.array([2.0, 1.0]),
        "hourly": np.array([[2.0, 1.0], [1.0, 2.0]]),
    }
    df = limits(s, factors, groups).set_index(["method", "selection"])
    assert df.loc[("cell", "strong"), "count"] == 1
    assert df.loc[("cell", "strong"), "high"] == 1
    assert df.loc[("fixed", "all"), "coverage"] == 1
    assert df.loc[("hourly", "all"), "low"] == 1
    with pytest.raises(ValueError, match="invalid sampling"):
        limits(s, {"bad": np.zeros(2)}, groups)
    s["lower"][1, 0] = 5
    with pytest.raises(ValueError, match="original limits"):
        limits(s, factors, groups)
