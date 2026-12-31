import numpy as np
import pytest

from hybrid_wind.strong_timing import counts, matches


def test_one_to_one_and_uncrossing():
    assert matches([1, 4], [4], 3) == 1
    assert matches([1, 4], [4, 7], 3) == 2
    assert matches([1, 4], [4, 7], 2) == 1
    assert matches([1, 4], [4, 7], 0) == 1


def test_decomposition_and_continuity():
    t = np.arange("2019-01-01T01", "2019-01-01T13", dtype="datetime64[h]")
    obs = np.array([9.0] * 6 + [8.0] * 5 + [9.0])
    model = np.array([9.0, 8, 8, 8, 8, 8, 9, 9, 9, 9, 8, 8])
    c = counts(t, obs, model)
    assert c == dict(
        n=12,
        observed=7,
        predicted=5,
        hits=1,
        false=4,
        within3=5,
        timing=4,
        misplaced=0,
        deficit=2,
        sustained=6,
        ranked_hits=3,
        ranked_within3=7,
    )
    obs[3] = np.nan
    assert counts(t, obs, model)["sustained"] == 0
    model[2] = np.nan
    with pytest.raises(ValueError):
        counts(t, obs, model)
    with pytest.raises(ValueError):
        counts(t[::-1], obs, obs)


def test_no_bridge_and_no_reports():
    t = np.arange(3).astype("datetime64[h]")
    x = np.array([8.0, 8.0, 9.0])
    y = np.array([9.0, np.nan, 8.0])
    assert counts(t, y, x)["misplaced"] == 1
    assert counts(t[::2], y[::2], x[::2])["within3"] == 0
    assert not any(counts(t, np.full(3, np.nan), x).values())
