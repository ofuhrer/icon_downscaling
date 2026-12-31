import numpy as np
import pytest

from hybrid_wind.annual_population import reconstruct


def test_expansion_uses_all_valid_hours_for_denominator():
    obs = np.array([[3.0, np.nan], [4.0, 2.0], [1.0, 1.0], [2.0, 2.0]])
    ctrl = np.array([[4.0, np.nan], [5.0, 3.0], [1.0, 1.0], [2.0, 1.0]])
    ix = np.array([0, 3])
    pred = np.array([[2.0, np.nan], [4.0, 2.0]])
    mae, bias = reconstruct(obs, ctrl, pred, ix, np.array([2.0, 2.0]))
    np.testing.assert_allclose(bias, [(2 - 4 + 4) / 4, (0 + 2) / 3])
    np.testing.assert_allclose(mae, [(2 + 4) / 4, (2 - 2) / 3])


def test_all_hours_agree_with_direct_errors_and_reject_bad_calendar():
    x = np.arange(36, dtype=float).reshape(12, 3)
    obs = np.where(x % 7 == 0, np.nan, x)
    predicted = x + np.sin(x)
    ix = np.arange(len(obs))
    mae, bias = reconstruct(obs, x, predicted, ix, np.ones(len(obs)))
    np.testing.assert_allclose(mae, np.nanmean(abs(predicted - obs), 0))
    np.testing.assert_allclose(bias, np.nanmean(predicted - obs, 0))
    for indices, w in [(ix[::-1], np.ones(12)), (ix, np.full(12, 2)), (ix // 2, np.ones(12))]:
        with pytest.raises(ValueError):
            reconstruct(obs, x, predicted, indices, w)
    predicted[1, 1] = np.nan
    with pytest.raises(ValueError):
        reconstruct(obs, x, predicted, ix, np.ones(len(obs)))
