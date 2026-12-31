import numpy as np
import pandas as pd
import pytest

from hybrid_wind.archive_holdouts import assign, screened


def test_dates_use_utc_end_exclude_change_days_and_do_not_backfill_moves():
    ends = np.arange("2009-12-31T23", "2010-01-02T02", dtype="datetime64[h]")
    m = pd.DataFrame(
        dict(
            nat_abbr=["A", "A", "B", "C"],
            smn=[True, True, True, False],
            height_ag=[10, 15, 5, 10],
            since_date=["2009-01-01", "2010-01-01", "2009-01-01", "2009-01-01"],
            till_date=["2010-01-01", None, None, None],
        )
    )
    ids = np.array(["A", "B", "C", "D"])
    ep = assign(ends, ids, m)
    np.testing.assert_array_equal(ep[:, 0], [0] + [-1] * 24 + [1, 1])
    np.testing.assert_array_equal(ep[:, 1:], -1)
    m.loc[0, "till_date"] = "2010-01-03"
    with pytest.raises(ValueError, match="overlapping"):
        assign(ends, ids, m)


def test_missing_calm_and_impossible_winds_are_distinct():
    y, q = screened(np.array([[1.0, np.nan, 0, 75, 76, -1, 5]]), np.array([[0, 0, 0, 0, 0, 0, -1]]))
    np.testing.assert_equal(y, [[1, np.nan, 0, 75, np.nan, np.nan, np.nan]])
    np.testing.assert_equal(q, [[0, 2, 3, 0, 4, 4, 1]])
    with pytest.raises(ValueError):
        screened(y, np.zeros(5))
