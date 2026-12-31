import numpy as np
import pytest
from hybrid_wind.network_transfer import standard, alternatives


def test_all_years_and_majority():
    years = np.repeat(np.arange(2005, 2025), 4)
    active = np.ones((80, 3), bool)
    active[:2, 0] = False
    active[-1, 1] = False
    active[-4:, 2] = False
    np.testing.assert_array_equal(standard(active, years), [False, True, False])
    with pytest.raises(ValueError):
        standard(active[4:], years[4:])


def test_networks_restrict_existing_reports_only():
    y = np.array([[1.0, np.nan, 3.0], [np.nan, 5.0, 6.0]])
    early = np.array([[True, True, False], [True, False, False]])
    fixed = np.array([True, True, False])
    cases = alternatives(y, early, fixed, 2)
    np.testing.assert_array_equal(cases["early"], [[1.0, np.nan, np.nan], [np.nan, np.nan, np.nan]])
    np.testing.assert_array_equal(cases["fixed"], cases["without"])
    np.testing.assert_array_equal(cases["dated"][:, 2], [3.0, 6.0])
    with pytest.raises(ValueError):
        alternatives(y, early, fixed, 1)


def test_network_scale_for_transfer_is_one_per_site():
    from hybrid_wind.network_transfer_score import ratios

    dense = np.array([[1.0, 2.0], [0.0, 2.0]])
    early = np.array([[2.0, 0.0], [0.0, 1.0]])
    ratio = ratios(dense, early)
    np.testing.assert_array_equal(ratio, [0.5, 4])
    np.testing.assert_array_equal((ratio * early).mean(0), dense.mean(0))
    with pytest.raises(ValueError):
        ratios(dense, early * 0)
    with pytest.raises(ValueError):
        ratios(dense, early[:1])
