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


def test_spatial_contrasts_use_squared_losses_and_common_sites():
    from hybrid_wind.wind_timescales import contrasts

    t = np.arange("2019-01-01T01", "2019-01-01T03", dtype="datetime64[h]")
    y = np.zeros((2, 4))
    pred = np.array([[1, 1, 2, 2], [1, 1, 2, 2]])
    ids = np.array(["a", "b", "c", "d"])
    _, sites = summarize(
        "national", t, ids, np.zeros(4), {"speed": (y, {"projected": pred, "grid": y})}
    )
    patch = dict(ids=ids, e=np.arange(4) * 100000, n=np.zeros(4))
    rows = contrasts(sites, patch, np.array([True, True, False, False]))
    r = rows[(rows.group == "all") & (rows.component == "total")].iloc[0]
    assert (r.mse, r.control, r.change, r.better, r.omit_min, r.omit_max) == (2.5, 0, 2.5, 0, 2, 3)
    assert rows.loc[rows.group.eq("10m") & rows.component.eq("station"), "change"].item() == 1.0
    sites.loc[sites.method == "grid", "hours"] += 1
    with pytest.raises(AssertionError):
        contrasts(sites, patch, np.ones(4, bool))


def test_report_weighted_daily_vectors_match_split_with_2023_margin():
    from hybrid_wind.vector_period import within_squared

    rng = np.random.default_rng(3)
    t = np.datetime64("2023-12-29T01") + np.arange(70)
    obs = rng.normal(size=(70, 2, 3))
    wind = rng.normal(size=obs.shape)
    obs[24:48, 0] = np.nan
    obs[50, 1, 1] = np.nan
    loss = within_squared(obs, wind)
    assert np.isnan(loss[50, 1]) and np.isnan(loss[24:48, 0]).all()
    result = split(t, obs[..., 1:], wind[..., 1:])
    np.testing.assert_allclose(np.nanmean(loss, 0), result["within"])
    with pytest.raises(ValueError):
        within_squared(obs[:-1], wind[:-1])


def test_vector_groups_prevent_reselecting_the_best_four_in_another_year():
    import pandas as pd
    from hybrid_wind.wind_timescales import vector_groups

    rows = []
    for period, sign in (("paired19", 1), ("paired23", -1)):
        for site in ["BUF", "PIL", "ROE", "COV", "AB", "CD"]:
            for method in ("projected", "background", "adjusted", "grid_blend", "corrected_turn"):
                d = sign if site in {"AB", "CD"} else -sign
                rows.append(
                    dict(
                        period=period,
                        site=site,
                        method=method,
                        metric="vector",
                        mean_distance=3 + (d if method == "projected" else 0),
                    )
                )
    frame = pd.DataFrame(rows)
    table = vector_groups(frame, {"AB"})
    assert (table[table.period.eq("paired23") & table.group.eq("four")].change == 1).all()
    assert (table[table.period.eq("paired23") & table.group.eq("others")].change == -1).all()
    with pytest.raises(ValueError, match="incomplete"):
        vector_groups(frame[frame.site != "PIL"], {"AB"})
