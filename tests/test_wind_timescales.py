import numpy as np
import pytest

from hybrid_wind.wind_timescales import split, summarize


def test_midnight_ends_previous_day_and_incomplete_days_have_report_weights():
    ends = np.arange("2023-12-30T23", "2023-12-31T03", dtype="datetime64[h]")
    y = np.array([[0.0, 1.0], [0.0, np.nan], [0.0, np.nan], [np.nan, 3.0]])
    p = np.array([[1.0, 2.0], [3.0, np.nan], [5.0, np.nan], [9.0, 4.0]])
    s = split(ends, y, p)
    np.testing.assert_array_equal(s["days"], [2, 2])
    np.testing.assert_array_equal(s["hours"], [3, 2])
    np.testing.assert_allclose(s["station"], [9.0, 1.0])
    np.testing.assert_allclose(s["daily"], [2.0, 0.0])
    np.testing.assert_allclose(s["within"], [2 / 3, 0.0])
    np.testing.assert_allclose(s["total"], [35 / 3, 1.0])


def test_vector_split_uses_both_components_and_common_pairs():
    t = np.arange("2023-01-01T01", "2023-01-01T04", dtype="datetime64[h]")
    obs = np.array([[[1.0, 1.0]], [[2.0, np.nan]], [[3.0, -1.0]]])
    pred = np.array([[[1.0, 2.0]], [[np.nan, 0.0]], [[5.0, -2.0]]])
    s = split(t, obs, pred)
    np.testing.assert_array_equal(s["hours"], [2])
    np.testing.assert_allclose(s["station"], [1.0])
    np.testing.assert_allclose(s["daily"], [0.0])
    np.testing.assert_allclose(s["within"], [2.0])
    np.testing.assert_allclose(s["total"], [3.0])
    table, _ = summarize(
        "period", t, np.array(["A"]), np.array([60]), {"vector": (obs, {"model": pred})}
    )
    assert list(table.group) == ["all", "high"]
    np.testing.assert_allclose(table.ratio, 2.0)
    np.testing.assert_allclose(table.alignment, 1.0)


def test_split_rejects_bad_hours_and_partial_forecasts():
    t = np.arange("2023-01-01T01", "2023-01-01T04", dtype="datetime64[h]")
    obs = np.ones((3, 1))
    for bad in [t[::-1], t[:2], t + np.timedelta64(15, "m")]:
        with pytest.raises(ValueError):
            split(bad, obs, obs)
    pred = obs.copy()
    pred[1, 0] = np.nan
    with pytest.raises(ValueError):
        split(t, obs, pred)
