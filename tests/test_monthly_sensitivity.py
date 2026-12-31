import numpy as np
import pytest

from hybrid_wind.monthly_sensitivity import half_samples


def test_half_sample_subsets_match_direct_expansion_and_retain_site_dependence():
    daily = np.array([[1.0, 2.0], [2.0, 4.0], [0.0, 0.0], [4.0, 8.0]])
    sizes = np.array([28, 31])
    base = np.array([-5.0, 20.0])
    centre = base + 28 * daily[:2].mean(0) + 31 * daily[2:].mean(0)
    draws = half_samples(centre, daily, sizes)
    expected = [base + 28 * daily[i] + 31 * daily[j] for i in (1, 0) for j in (3, 2)]
    np.testing.assert_allclose(draws, expected)
    np.testing.assert_allclose(draws[:2] + draws[::-1][:2], np.tile(2 * centre, (2, 1)))
    with pytest.raises(ValueError):
        half_samples(centre, daily[1:], sizes)
    with pytest.raises(ValueError):
        half_samples(centre, daily, np.array([1, 31]))
