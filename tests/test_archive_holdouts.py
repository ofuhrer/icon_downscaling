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


def test_calendar_cut_requires_joint_support_and_preserves_holes():
    from hybrid_wind.holdout_composition import support, scores

    obs = np.ones((10, 3))
    obs[0, 0:2] = np.nan
    mask = np.ones_like(obs, dtype=bool)
    mask[1, 1:] = False
    selected = support(obs, mask)
    np.testing.assert_array_equal(selected.sum(0), [9, 0, 9])
    assert not selected[0, 0] and not selected[1, 2]
    pred = np.ones_like(obs)
    pred[:, 1] = 100
    pred[0, 0] = 50
    out = scores(obs, {"test": pred}, selected)["test"]
    assert out["mae"] == 0 and out["n"] == 18 and out["sites"] == 2
    with pytest.raises(ValueError):
        support(obs, mask.T)


def test_two_network_effects_share_interaction_equally():
    from hybrid_wind.holdout_composition import decompose

    assert decompose(1, 2, 3, 6) == dict(verification=3, conditioning=2, total=5)
    assert decompose(1, 1, 3, 3) == dict(verification=2, conditioning=0, total=2)


def test_context_matching_and_changes_within_repeated_installation_id():
    from hybrid_wind.archive_masts import nearby, site_record

    m = pd.DataFrame(
        dict(
            nat_abbr=["A", "A", "A", "B"],
            smn=[True] * 4,
            e_coord=[0, 30, 50, 0],
            n_coord=[0, 40 - 1, 0, 0],
            height_ag=[10, 9, 10, 10],
            height_on_roof=[0, 7, 0, 0],
            installation_id=[3, 3, 4, 5],
        )
    )
    sel = nearby(m, np.array(["A"]), np.zeros(1), np.zeros(1))
    assert len(sel) == 2
    a = site_record(np.array([0, 0, 1]), sel)
    assert a["episodes"] == 2 and a["ids"] == 1 and 49 < a["move"] < 50
    assert a["height"] == 1 and a["roof"] == 7 and not a["standard"]
    assert site_record([0], sel)["standard"]
    with pytest.raises(ValueError):
        site_record([-1, 0], sel)
