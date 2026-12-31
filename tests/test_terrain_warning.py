import numpy as np
import pytest
from hybrid_wind.terrain_warning import alternatives, scores
from hybrid_wind.interval_transfer import evaluate


def test_two_winds_must_both_exceed_and_only_raise_upper_limit():
    upper = np.array([5.0, 6.0, 6.0])
    a = np.array([7.0, 7.003, 4.0])
    b = np.array([4.0, 8.0, 7.0])
    out = alternatives(upper, a, b)
    np.testing.assert_allclose(out["both"], [5, 7.005, 6])
    np.testing.assert_array_equal(out["current"], upper)
    for key in ("surface", "background"):
        assert np.all(out["both"] <= out[key])
    with pytest.raises(ValueError):
        alternatives(upper, a, b * np.nan)


def test_score_is_the_retained_90_percent_interval_score():
    y = np.array([0.0, 4.0, 10.0, np.nan])
    lo = np.ones(4)
    hi = lo * 7
    ok = np.isfinite(y)
    np.testing.assert_allclose(
        np.nanmean(scores(y, lo, hi)), evaluate(y[ok], lo[ok], hi[ok])["score"]
    )
