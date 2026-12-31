import numpy as np
import pytest

from hybrid_wind.corridor_exposure import ARMS, band, check, sample, skyline, weights
from hybrid_wind.corridor_events import draw


def test_weights_balance_within_groups_and_ignore_empty_sites():
    tpi = np.array([-55, -76, -50, 50, 100, 51, 20, 9])
    smn = np.array([True, False] * 4)
    j = np.repeat(np.arange(8), [1, 8, 3, 2, 5, 4, 0, 7])
    w = weights(j, tpi, smn)
    for v in w.values():
        assert v.sum() == pytest.approx(len(j))
    count = np.bincount(j, weights=w["site"])
    np.testing.assert_allclose(count[count > 0], len(j) / 7)
    for k in (-1, 0, 1):
        select = band(tpi)[j] == k
        for network in (True, False):
            assert w["network"][select & (smn[j] == network)].sum() == pytest.approx(
                select.sum() / 2
            )
    with pytest.raises(ValueError, match="lacks a network"):
        weights(j[1:], tpi, smn)


def test_skyline_is_independent_of_azimuth_origin():
    a = np.arange(32, dtype=float)[:, None] / 32 - 0.5
    s = skyline(a)
    np.testing.assert_array_equal(s, skyline(np.roll(a, 7, axis=0)))
    np.testing.assert_allclose(s[0], [a.mean(), -0.5, 15 / 32, 0.5])
    with pytest.raises(ValueError, match="terrain"):
        skyline(a[1:])


def test_identical_sample_and_standard_height_control():
    z = np.arange(11 * 12, dtype="f4").reshape(4, 3, 11)
    y = np.arange(12, dtype=float).reshape(4, 3)
    z[0, 1, 0] = np.nan
    train = np.array([True, False, True, True])
    fields, obs, j = sample(z, y, train)
    original, event = draw(z, y, train)
    np.testing.assert_array_equal(fields, original)
    np.testing.assert_array_equal(obs > 8, event)
    np.testing.assert_array_equal(j, obs % 3)
    mast = np.array([[10.0, 0.0], [6.0, 0.0], [10.0, 8.0]])
    expected = np.zeros((4, 3, 2))
    common = {k: expected.copy() for k in ARMS}
    common["sensor"][:, 1:, 0] = 3
    check(common, expected, mast)
    common["sensor"][0, 0, 0] = 1
    with pytest.raises(AssertionError):
        check(common, expected, mast)


def test_calendar_uses_start_month_and_counts_missing_hours():
    from hybrid_wind.corridor_exposure_score import calendar

    dates = np.arange("2020-01-01T01", "2021-01-01T01", dtype="datetime64[h]")
    keep = (dates > dates[71]) & (dates <= dates[-3])
    y = np.zeros((keep.sum(), 2))
    y[:3, 1] = np.nan
    good, restore = calendar(2020, dates[keep], y)
    np.testing.assert_array_equal(good, [True, False])
    assert np.isnan(restore(y)[-2:]).all()
    assert restore(y).shape == (8784, 2)
    with pytest.raises(ValueError, match="misaligned"):
        calendar(2020, dates[keep][::-1], y)


def test_early_mask_changes_use_all_modelled_hours():
    from hybrid_wind.corridor_exposure_sparse import shifts

    orig = np.zeros((2, 3, 2))
    early = np.array([[[2.0, 0.1], [0.0, 0.3], [0.0, 0.5]], [[0.0, 0.5], [2.0, 0.4], [0.0, 0.1]]])
    keep = np.array([True, False, True])
    v = shifts(orig, early, keep)
    assert v["over01"] == 1 and v["mean_abs"] == 0.5
    assert v["freq_abs_pp"] == pytest.approx(30.0)
    assert shifts(early, orig, keep)["mean"] == -0.5
    with pytest.raises(ValueError, match="invalid paired"):
        shifts(orig, early[:1], keep)


def test_toggle_only_uses_available_contemporary_reports():
    from hybrid_wind.corridor_station_effect import toggle

    v = np.array([[2.0, np.nan, 4.0], [1.0, 4.0, 5.0]])
    early = np.array([[True, False, True], [False, False, True]])
    d = toggle(v, early, 1)
    np.testing.assert_array_equal(d["dense"], v)
    np.testing.assert_array_equal(d["early"], np.where(early, v, np.nan))
    np.testing.assert_array_equal(d["plus"], [[2.0, np.nan, 4.0], [np.nan, 4.0, 5.0]])
    np.testing.assert_array_equal(d["without"], [[2.0, np.nan, 4.0], [1.0, np.nan, 5.0]])
    with pytest.raises(ValueError, match="absent"):
        toggle(v, early, 2)


def test_calendar_masks_drop_leap_days_and_align_midnight():
    from hybrid_wind.corridor_history_effect import calendar_rows

    ending = np.arange("2005-01-01T01", "2025-01-01T01", dtype="datetime64[h]")
    start = np.arange("2020-01-01T00", "2020-12-31T22", dtype="datetime64[h]")
    start = start[start.astype("datetime64[D]") != np.datetime64("2020-02-29")]
    for year in (2005, 2008, 2020, 2024):
        ix = calendar_rows(ending, start + np.timedelta64(1, "h"), year)
        midnight = "02-29" if year % 4 == 0 else "03-01"
        assert str(ending[ix[1415]]) == f"{year}-{midnight}T00"
        assert str(ending[ix[1416]]) == f"{year}-03-01T01"
        assert str(ending[ix[-1]]) == f"{year}-12-31T22"


def test_pseudo_trend_is_per_decade_and_signed():
    from hybrid_wind.corridor_history_effect import summarize

    v = np.column_stack([np.arange(20) * 0.02, np.r_[np.ones(10), np.zeros(10)]])
    change = summarize(v)
    assert change["per_decade"][0] == pytest.approx(0.2)
    assert change["step_year"][1] == 2015
    assert change["step"][1] == -1
