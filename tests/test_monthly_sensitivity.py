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


def test_2023_year_end_margin_is_missing_and_other_gaps_rejected():
    from hybrid_wind.monthly_estimates import align_points
    from hybrid_wind.verification_plan import annual_sets

    ends = np.arange("2023-01-01T01", "2023-12-31T23", dtype="datetime64[h]")
    values = np.ones((8758, 1))
    values[-742:-669] = np.nan
    p = dict(
        ending=ends, ids=["a"], tpi=[0], obs=values, blend=values, mlwind=values, directional=values
    )
    result = align_points(p, 2023)
    for key in ("obs", "blend", "mlwind", "directional"):
        assert np.isnan(result[key][-2:]).all()
        np.testing.assert_array_equal(result[key][:-2], values)
    assert annual_sets(ends, np.isfinite(values))[1][0]
    assert not annual_sets(result["ending"], np.isfinite(result["obs"]))[1][0]
    with pytest.raises(AssertionError):
        align_points(dict(p, ending=ends[1:]), 2023)
    with pytest.raises(AssertionError):
        align_points(dict(p, ending=result["ending"]), 2023)
