import numpy as np
import pytest
from hybrid_wind.matched_changes import align, masked, sampled_change


def test_same_draw_preserves_shared_day_errors_and_gaps():
    sizes = np.array([4])
    ix = np.arange(48)
    y = np.ones((96, 1))
    y[4] = np.nan
    obs = [y, y + 1]
    target = np.repeat([1.0, 3.0], 24)[:, None]
    err, se, changes = sampled_change(obs, obs, [target, target + 1], ix, sizes)
    np.testing.assert_allclose(err, 0)
    np.testing.assert_allclose(se, 0)
    np.testing.assert_allclose(changes, 0)
    with pytest.raises(ValueError, match="unpaired"):
        sampled_change([y, np.ones_like(y)], obs, [target, target], ix, sizes)


def test_calendar_embargo_and_monthly_pairing():
    def records(year, n):
        return dict(
            ending=np.datetime64(f"{year}-01-01T01") + np.arange(n),
            ids=np.array(["A", "B"]),
            tpi=np.zeros(2),
            obs=np.ones((n, 2)),
        )

    a, b = records(2019, 8760), records(2023, 8758)
    a["obs"][0, 0] = np.nan
    b["obs"][:100, 1] = np.nan
    ok, keep, ix, sizes = align(a, b)
    assert ok.sum() == 2 * 8758 - 101
    np.testing.assert_equal(keep, [True, False])
    assert sizes.sum() == 365 and len(ix) == 576
    assert not ok[-2:].any()
    for d in (a, b):
        np.testing.assert_equal(np.isfinite(masked(d["obs"], ok)), ok)
    with pytest.raises(ValueError):
        masked(b["obs"], np.ones_like(ok))
    b["ending"][-1] += np.timedelta64(1, "h")
    with pytest.raises(AssertionError):
        align(a, b)


def test_repeated_draws_match_direct_two_day_expansion():
    from hybrid_wind.matched_changes import sensitivity

    y = np.ones((96, 1))
    obs = [y, y]
    target = [y, y + np.repeat([0.0, 1.0, 2.0, 3.0], 24)[:, None]]
    weights = np.array([[2.0, 0.0, 2.0, 0.0], [0.0, 2.0, 0.0, 2.0]])
    r = sensitivity(obs, target, obs, weights, {"other": [y, y + 1.25]})
    assert r["exact"] == r["average"] == 1.5
    assert r["site_mae"] == r["score_mae"] == 0.5
    assert r["other_win_fraction"] == 0.5
    exact = sensitivity(obs, target, target, weights, {"other": [y, y + 1.25]})
    assert exact["site_mae"] == 0.0
    assert exact["other_win_fraction"] == 0.0
