import numpy as np
import pandas as pd
import pytest

from hybrid_wind.corridor_quantile import candidates, loss, metrics, select


def test_score_penalizes_both_tails_and_skips_absent_reports():
    y = np.array([[1.0, 8.0], [np.nan, 10.0], [4.0, 5.0]])
    lo = np.full_like(y, 2)
    hi = np.full_like(y, 7)
    score = loss(y, lo, hi)
    np.testing.assert_array_equal(score, [[25, 25], [np.nan, 65], [5, 5]])
    m = metrics(y, lo, hi, score, True)
    assert (m["n"], m["above"], m["strong"], m["missed"]) == (5, 2, 1, 1)
    assert m["score"] == 25
    assert m["site_score"] == pytest.approx((15 + 95 / 3) / 2)
    with pytest.raises(ValueError):
        loss(y, hi, lo)


def test_direct_never_crosses_point_and_uniform_matches_added_width():
    hi = np.array([[5.0, 5.0, 5.0]])
    speed = hi - 2
    good = np.array([[True, True, False]])
    arms = dict(candidates(hi, speed, np.array([[1.0, 7.0, 10.0]]), good))
    assert all((a > speed).all() for a in arms.values())
    np.testing.assert_array_equal(arms["widen"], [[5, 7, 10]])
    np.testing.assert_array_equal(arms["uniform"], hi + 1)


def test_choose_lower_score_subject_to_development_guards():
    f = pd.DataFrame(
        [
            ("control", 10, 4, 0.905, 6),
            ("q25", 10, 4.1, 0.90, 5),
            ("q50", 11, 4, 0.90, 4),
            ("q75", 9, 4.4, 0.90, 4),
            ("q100", 9, 4, 0.87, 4),
            ("uniform", 9, 4.1, 0.90, 3),
        ],
        columns=["method", "missed", "width", "coverage", "site_score"],
    )
    f["group"] = "all"
    assert select(f) == "q25"
    assert select(f.drop(index=1)) == "control"
