import numpy as np
import pytest
from hybrid_wind.sparse_day import match


def test_dated_station_relocation_and_different_site_order():
    ids = np.array(["A", "B"])
    panel = dict(
        ids=ids[::-1],
        station=np.array(["A", "A", "B"]),
        row=np.array([3, 5, 8]),
        col=np.array([1, 1, 6]),
        ending_utc=np.arange(3),
        episode=np.array([[2, 0], [2, 0], [2, 1]]),
        speed=np.array([[2, 1], [0, 1], [2, 1]]),
        quality=np.array([[0, 0], [3, 0], [0, 0]]),
    )

    def check(ends):
        return match(panel, np.array(ends), ids, np.array([3, 8]), np.array([1, 6]))

    np.testing.assert_array_equal(check([0, 1]), [[0, 0, 1], [1, 0, 0], [2, 0, 0], [2, 1, 1]])
    with pytest.raises(AssertionError):
        check([2])
    panel["episode"][0, 1] = -1
    with pytest.raises(ValueError, match="installation"):
        check([0])
