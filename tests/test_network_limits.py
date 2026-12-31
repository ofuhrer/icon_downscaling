import numpy as np
import pytest

from hybrid_wind.interval_transfer import evaluate
from hybrid_wind.network_limits import loss, resample


def test_losses_match_verification_including_bounds_and_gaps():
    y = np.array([[1.0, 2.0, 3.0, 8.0, np.nan]])
    low = np.array([[1.0, 3.0, 0.0, 0.0, 0.0]])
    high = np.array([[2.0, 4.0, 3.0, 5.0, 1.0]])
    data = loss(y, low, high)
    ok = np.isfinite(y)
    expected = evaluate(y[ok], low[ok], high[ok])
    for k in ("coverage", "score", "width"):
        assert np.isnan(data[k][0, -1])
        assert np.nanmean(data[k]) == pytest.approx(expected[k])
    assert np.nansum(data["upper_miss"]) == expected["high"] == 1
    with pytest.raises(ValueError):
        loss(y, low, low - 1)


def test_resampling_respects_missing_hours_site_weights_and_partial_year():
    valid = np.ones((46, 2), bool)
    valid[:12, 0] = False
    d = np.ones_like(valid, float)
    d[24:, 1] = 3
    d[~valid] = np.nan
    s = np.array([[1, 1], [0, 2]])
    t = np.array([[2, 0], [0, 2]])
    paired = resample(d, valid, s, t)
    assert paired["change"] == pytest.approx(1 + 44 / 80)
    assert paired["low"] == pytest.approx(1.05)
    assert paired["high"] == pytest.approx(2.95)
    with pytest.raises(ValueError):
        resample(d[:-1], valid[:-1], s, t)
    with pytest.raises(ValueError):
        resample(d, np.zeros_like(valid), s, t)
