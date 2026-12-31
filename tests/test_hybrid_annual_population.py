import numpy as np
import pytest

from hybrid_wind.annual_population import reconstruct


def test_expansion_uses_all_valid_hours_for_denominator():
    obs = np.array([[3.0, np.nan], [4.0, 2.0], [1.0, 1.0], [2.0, 2.0]])
    ctrl = np.array([[4.0, np.nan], [5.0, 3.0], [1.0, 1.0], [2.0, 1.0]])
    ix = np.array([0, 3])
    pred = np.array([[2.0, np.nan], [4.0, 2.0]])
    mae, bias = reconstruct(obs, ctrl, pred, ix, np.array([2.0, 2.0]))
    np.testing.assert_allclose(bias, [(2 - 4 + 4) / 4, (0 + 2) / 3])
    np.testing.assert_allclose(mae, [(2 + 4) / 4, (2 - 2) / 3])


def test_all_hours_agree_with_direct_errors_and_reject_bad_calendar():
    x = np.arange(36, dtype=float).reshape(12, 3)
    obs = np.where(x % 7 == 0, np.nan, x)
    predicted = x + np.sin(x)
    ix = np.arange(len(obs))
    mae, bias = reconstruct(obs, x, predicted, ix, np.ones(len(obs)))
    np.testing.assert_allclose(mae, np.nanmean(abs(predicted - obs), 0))
    np.testing.assert_allclose(bias, np.nanmean(predicted - obs, 0))
    for indices, w in [(ix[::-1], np.ones(12)), (ix, np.full(12, 2)), (ix // 2, np.ones(12))]:
        with pytest.raises(ValueError):
            reconstruct(obs, x, predicted, indices, w)
    predicted[1, 1] = np.nan
    with pytest.raises(ValueError):
        reconstruct(obs, x, predicted, ix, np.ones(len(obs)))


def test_population_effects_match_paired_error_differences():
    import pandas as pd
    from hybrid_wind.annual_population import population_change

    rows = []
    for year in (2019, 2023):
        for panel, offset in zip(("own", "intersection", "fixed_sites", "paired"), (10, 6, 5, 3)):
            for method, speed in [
                ("grid_blend", 4),
                ("mlwind", 2),
                ("projected", offset if year == 2023 else 1),
            ]:
                rows.append(
                    dict(year=year, panel=panel, site="A", method=method, hourly=speed, bias=-speed)
                )
    frame = pd.DataFrame(rows)
    for r in population_change(frame).itertuples():
        assert (r.total, r.annual_selection, r.joint_selection, r.missing_hours, r.matched) == (
            9,
            4,
            1,
            2,
            2,
        )
    with pytest.raises(ValueError):
        population_change(frame.iloc[:-1])


def test_valley_reports_distinguish_station_and_hour_omissions():
    from hybrid_wind.annual_population import valley_coverage

    obs = np.array([[9, 9, 8, 12], [9, np.nan, 11, 12]])
    use = np.isfinite(obs)
    use[0, 0] = False
    row = valley_coverage(
        2019,
        "paired",
        obs,
        use,
        np.array([-70, -80, -90, -50]),
        np.array([True, False, True, True]),
    )
    assert (row["valley_sites"], row["all_events"], row["at_sites"], row["eligible"]) == (
        2,
        4,
        3,
        2,
    )
