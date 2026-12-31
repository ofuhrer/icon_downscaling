import numpy as np
import pytest

from hybrid_wind.corridor_events import compare, draw, metrics


def test_events_use_the_same_training_mask_and_strict_threshold():
    x = np.zeros((3, 3, 11))
    x[0, 0, 0] = np.nan
    y = np.array([[np.nan, 8.0, 8.1], [9.0, 9.0, 9.0], [0.0, 1.0, 2.0]])
    train = np.array([True, False, True])
    z, events = draw(x, y, train)
    assert len(z) == 5 and events.sum() == 1
    y[0, 1] = np.nan
    with pytest.raises(ValueError, match="missing training"):
        draw(x, y, train)


def test_events_do_not_count_missing_station_hours():
    y = np.array([[9.0, np.nan], [4.0, 8.0]])
    p = np.array([[0.5, 0.95], [0.25, 0.75]])
    result = metrics(y, p)
    assert (result["n"], result["events"], result["hits"], result["false"]) == (3, 1, 1, 1)
    assert result["expected"] == 1.5
    assert result["brier"] == pytest.approx((0.25 + 0.0625 + 0.5625) / 3)
    assert result["frequency_mae"] == pytest.approx(100 * (0.125 + 0.75) / 2)
    p[1, 0] = 1.01
    with pytest.raises(ValueError, match="incomplete"):
        metrics(y, p)


def test_event_bootstrap_pairs_brier_and_frequency_on_matched_hours():
    n = 8760
    when = np.datetime64("2019-01-01T01") + np.arange(n).astype("timedelta64[h]")
    y = np.zeros((n, 2))
    y[::4] = 10
    y[1::12, 0] = np.nan
    p, q = np.full_like(y, 0.2), np.full_like(y, 0.5)
    pair = compare(y, p, q, np.array([0.0, 100000.0]), np.zeros(2), 2019, when)
    for i, (k, scale) in enumerate([("site_brier", 1), ("frequency_mae", 100)]):
        assert pair.iloc[i].change == pytest.approx((metrics(y, p)[k] - metrics(y, q)[k]) / scale)
