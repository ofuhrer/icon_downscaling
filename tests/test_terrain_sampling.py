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
