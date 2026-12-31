import pytest
from hybrid_wind.season_sample import WAVES, PILOTS, planned


def test_frozen_draws_and_cpu_control():
    assert WAVES == (
        ("2019-02-05", "2019-05-16", "2019-08-10", "2019-11-30"),
        ("2019-02-09", "2019-05-14", "2019-08-31", "2019-11-06"),
    )
    from hybrid_wind.season_sample import MONTHLY, EXTENSION
    from collections import Counter

    from hybrid_wind.season_sample import REPLICATION, REPLICA_BATCHES

    assert REPLICA_BATCHES[0] == ("2023-01-04", "2023-04-19", "2023-07-22", "2023-10-27")
    from hybrid_wind.season_sample import EIGHT_MONTHS, REPLICA_INTERIM

    assert REPLICA_INTERIM == {"2023" + day[4:] for day in EIGHT_MONTHS}
    assert len(REPLICA_BATCHES) == 6
    for batch in REPLICA_BATCHES:
        assert [(int(d[5:7]) - 1) // 3 for d in batch] == list(range(4))
    assert REPLICATION == {"2023" + day[4:] for day in MONTHLY}
    from hybrid_wind.season_sample import OPENING

    assert OPENING == {f"2019-01-0{i}" for i in (1, 2, 3, 5, 6, 7)}
    from hybrid_wind.season_sample import JANUARY, JANUARY_FILL

    assert JANUARY == tuple(f"2019-01-{i:02}" for i in range(1, 32))
    assert JANUARY_FILL == set(JANUARY[10:]) - {"2019-01-15"}
    assert len(PILOTS) == 76
    assert PILOTS - MONTHLY - REPLICATION - OPENING - JANUARY_FILL == {"2019-01-10", "2005-07-24"}
    assert Counter(day[5:7] for day in MONTHLY) == {f"{i:02d}": 2 for i in range(1, 13)}
    assert EXTENSION == (
        ("2019-01-04", "2019-04-19", "2019-07-22", "2019-10-27"),
        ("2019-01-15", "2019-04-15", "2019-07-17", "2019-10-06"),
        ("2019-03-12", "2019-06-21", "2019-09-28", "2019-12-26"),
        ("2019-03-17", "2019-06-28", "2019-09-30", "2019-12-03"),
    )
    for day in PILOTS:
        planned(day + "T00")
    for invalid in (
        "2005-07-23T00",
        "2005-07-25T00",
        "2019-01-08T00",
        "2019-02-05T12",
        "2019-02-05",
        "2019-05-17T00",
        "2020-11-30T00",
    ):
        with pytest.raises(ValueError):
            planned(invalid)


def test_opening_preserves_historical_and_original_window_guards(tmp_path):
    from datetime import datetime
    from hybrid_wind.window_plan import request

    start = datetime(2019, 1, 1)
    with pytest.raises(ValueError):
        request(tmp_path, start, 1)
    for params in ({"historical": True}, {"replication": True}):
        with pytest.raises(ValueError):
            request(tmp_path, start, 1, opening=True, **params)
    for day, n in ((start, 2), (start.replace(day=4), 1), (start.replace(hour=1), 1)):
        with pytest.raises(ValueError):
            request(tmp_path, day, n, opening=True)


def test_sealed_extract_requires_marker_and_matching_bytes(tmp_path):
    import numpy as np
    from hybrid_wind.replay import save
    from hybrid_wind.season_read import publish_extract
    from hybrid_wind.daily import sealed

    day = WAVES[0][0]
    path = tmp_path / (day + ".npz")
    save(path, values=np.arange(3))
    src, sha = publish_extract(tmp_path, day)
    assert src == path and len(sha) == 64
    path.write_bytes(b"incomplete")
    with pytest.raises(ValueError, match="digest"):
        sealed(tmp_path, day)


def test_projection_transitions_keep_missing_and_threshold_out_of_hits():
    import numpy as np
    from hybrid_wind.season_score import effects

    y = np.array([[9.0, 10.0], [8.0, 7.0], [np.nan, 4.0]])
    before = np.array([[9.0, 8.0], [9.0, 8.0], [16.0, 2.0]])
    after = np.array([[8.0, 9.0], [7.0, 9.0], [1.0, 2.0]])
    changes = effects(y, before, after)
    for k in ("lost_hits", "new_hits", "lost_false", "new_false"):
        assert changes[k] == 1
    assert changes["change"] == pytest.approx((-1.5 + 2 / 3) / 2)
    assert changes["absolute"] == pytest.approx((1.5 + 2 / 3) / 2)
    with pytest.raises(ValueError):
        effects(y, before, after[:1])


def test_directional_errors_share_masks_include_threshold_and_skip_calm():
    import numpy as np
    from hybrid_wind.season_score import losses

    obs = np.array([[1.0, 2.5, 4.0, np.nan]])
    measured = np.stack((obs, obs, obs * 0), axis=-1)
    a = np.nan_to_num(measured)
    b = a[..., [0, 2, 1]].copy()
    b[0, 2] = 0.0
    result = losses(obs, measured, dict(projected=b[..., 0]), dict(projected=b, adjusted=a))
    np.testing.assert_equal(result["angle1"]["adjusted"], [[0.0, 0.0, np.nan, np.nan]])
    np.testing.assert_equal(result["angle2.5"]["projected"], [[np.nan, 90.0, np.nan, np.nan]])
    assert result["vector"]["projected"][0, 2] == 4


def test_difference_estimator_enumerated_days_under_missingness():
    import numpy as np
    from hybrid_wind.season_sampling import estimate, draws

    strata = np.array([0, 0, 1, 1, 1])
    w = draws(strata, 1, 31)
    np.testing.assert_equal(w[:, :2].sum(1), 2)
    np.testing.assert_equal(w[:, 2:].sum(1), 3)
    choices = np.array(
        [[2 * (a == d) + 3 * (b == d) for d in range(5)] for a in range(2) for b in range(2, 5)]
    )
    y = np.arange(240, dtype=float).reshape(120, 2) % 11
    y[12:72, 0] = np.nan
    y[72:, 1] = np.nan
    x = np.arange(240, dtype=float).reshape(120, 2) % 7
    z = x + 0.5
    truth = estimate(y, x, np.ones((1, 5)))
    corrected = estimate(y, x, choices, z)
    exact = estimate(y, x, choices, x)
    for ref, adjusted, oracle in zip(truth, corrected, exact, strict=True):
        np.testing.assert_allclose(adjusted.mean(0), ref[0])
        np.testing.assert_allclose(oracle, np.broadcast_to(ref, oracle.shape))
    assert np.isnan(estimate(y, x, choices)[0]).any()
    with pytest.raises(ValueError):
        draws(strata, 3)


def test_upper_tail_includes_false_events_and_respects_missing_obs():
    import numpy as np
    from hybrid_wind.season_budget import components, summarize

    obs = np.array([[12.0], [4.0], [8.0], [np.nan]])
    pred = np.array([[6.0], [11.0], [9.0], [99.0]])
    values = components(obs, pred)
    np.testing.assert_equal(values["excess"].ravel(), [-4, 3, 1, 0])
    np.testing.assert_equal(values["capped"].ravel(), [-2, 4, 0, 0])
    np.testing.assert_equal(values["observed_strong"].ravel(), [-6, 0, 0, 0])
    result = summarize({k: v.sum(0) / 3 for k, v in values.items()})
    assert result["site_mae"] == pytest.approx(2 / 3)
    assert result["excess_mae"] == 0
    pred[0, 0] = np.nan
    with pytest.raises(ValueError):
        components(obs, pred)


def test_paired_day_variance_matches_exhaustive_sampling():
    from itertools import combinations, product
    import numpy as np
    from hybrid_wind.season_budget import expand

    sizes = np.array([2, 3, 4])
    pop = np.arange(18, dtype=float).reshape(9, 2) ** 2
    draws = product(*(combinations(s, 2) for s in np.split(pop, [2, 5])))
    estimates = [expand(np.concatenate(d), sizes) for d in draws]
    total, se = np.stack(estimates).transpose(1, 0, 2)
    np.testing.assert_allclose(total.mean(0), pop.sum(0))
    np.testing.assert_allclose((se**2).mean(0), total.var(0))
    common = np.array([1, -1, 2, -2, 3, -3])
    _, v = expand(np.stack([common, -common], 1).mean(1), sizes)
    assert v == 0
    with pytest.raises(ValueError):
        expand(pop, sizes)


def test_prominence_screen_limits_relaxation_and_preserves_an_upward_increment():
    import numpy as np
    from hybrid_wind.prominence_screen import relax

    base = np.array([[12.0, 12.0, 12.0, 12.0, 4.0, 8.0]])
    t = np.full_like(base, 6.0)
    tpi = np.array([-50.0, 50.0, 125.0, 200.0, 250.0, 300.0])
    np.testing.assert_allclose(relax(base, t, tpi), [[6.0, 6.0, 6.5, 7.0, 6.0, 6.4]])
    with pytest.raises(ValueError):
        relax(base, t, tpi[:-1])


def test_joint_coverage_counts_unavailable_hours_and_ending_midnight():
    import numpy as np
    from hybrid_wind.season_budget import calendar_mask
    from hybrid_wind.verification_plan import annual_sets

    ends = np.arange("2019-01-01T01", "2020-01-01T01", dtype="datetime64[h]")
    data = dict(ids=np.array(["a", "b"]), ending=ends[74:], obs=np.zeros((len(ends) - 74, 2)))
    data["obs"][0, 0] = np.nan
    np.testing.assert_array_equal(annual_sets(*calendar_mask(data, 2019))[1], [False, True])
    data["ending"][-1] += np.timedelta64(1, "h")
    with pytest.raises(ValueError):
        calendar_mask(data, 2019)


def test_station_to_cell_attribution_uses_change_in_residual():
    import numpy as np
    from hybrid_wind.season_attribution import contributions

    x = np.array([[5.0, 3.0, 4.0, 6.0, 4.0, 5.0, 4.5]])
    d = contributions(*x.T)
    assert d["statistical_increment"] == -1
    assert d["interpolation"] == 1
    assert d["transfer"] == -2
    assert d["net"] == -1.5
    with pytest.raises(ValueError):
        contributions(*x.T[:-1], np.ones(2))


def test_terrain_attribution_shares_interactions_and_cancels_constant():
    import numpy as np
    from hybrid_wind.terrain_swap import allocate

    z = np.arange(32)
    v = 3.0 + (z & 1) + 6.0 * ((z & 6) == 6)
    terms = allocate(v[:, None])
    np.testing.assert_allclose(np.stack(list(terms.values())).ravel(), [1.0, 3.0, 3.0, 0.0, 0.0])
    with pytest.raises(ValueError):
        allocate(v[:-1])


def test_prominence_interpolation_and_irreducible_convex_gap():
    import numpy as np
    from hybrid_wind.terrain_swap import four_cells

    x = np.arange(3) * 250
    y = x[::-1]
    z = y[:, None] + 2 * x[None, :]
    east, north = np.array([20, 125]), np.array([430, 375])
    values = four_cells(x, y, z, east, north, np.array([1100, 125]))
    np.testing.assert_allclose(values["bilinear"], north + 2 * east)
    np.testing.assert_allclose(values["gap"], [100, -125])
    with pytest.raises(ValueError):
        four_cells(x, y, z, east - 30, north, north)


def test_old_and_new_producer_pins_remain_separate():
    from hybrid_wind.season_sample import EXTENSION
    from hybrid_wind.season_read import producer, PRODUCER, ADDITIONAL, REPLICA, SPARSE
    from hybrid_wind.season_sample import REPLICATION, OPENING
    from hybrid_wind.season_read import FIRST_WEEK

    assert len({PRODUCER, ADDITIONAL, REPLICA, SPARSE, FIRST_WEEK}) == 5
    for day in OPENING:
        assert producer(day) == FIRST_WEEK
    assert producer("2005-07-24") == SPARSE
    for day in REPLICATION:
        assert producer(day) == REPLICA
    for batch in WAVES:
        for day in batch:
            assert producer(day) == PRODUCER
    for batch in EXTENSION:
        for day in batch:
            assert producer(day) == ADDITIONAL
    for day in ("2005-07-23", "2019-01-10", "2019-05-17", "2023-01-10", "2023-05-17"):
        with pytest.raises(ValueError):
            producer(day)


def test_monthly_difference_preserves_missing_hours_and_month_pairs():
    import numpy as np
    from hybrid_wind.monthly_estimates import estimate
    from hybrid_wind.season_budget import components

    sizes = np.array([2, 3])
    obs = np.arange(120, dtype=float).reshape(-1, 1) % 10
    obs[:24] = np.nan
    proxy = np.nan_to_num(obs) + 0.75
    target = proxy + np.repeat([1, -1, 2, 0, 1], 24)[:, None]
    exact = components(obs, target)
    rows = []
    for a, b in ((2, 3), (2, 4), (3, 4)):
        ix = (np.array([0, 1, a, b])[:, None] * 24 + np.arange(24)).ravel()
        rows.append(estimate(obs, proxy, ix, target[ix], sizes))
    for key, v in exact.items():
        estimates = np.stack([r[0][key] for r in rows])
        np.testing.assert_allclose(estimates.mean(0), v.sum(0) / 96, atol=1e-12)
        np.testing.assert_allclose(
            estimates.var(0), np.mean([r[1][key] ** 2 for r in rows], axis=0), atol=1e-12
        )
    with pytest.raises(ValueError):
        estimate(obs, proxy, ix[::-1], target[ix], sizes)
    with pytest.raises(AssertionError):
        estimate(obs, proxy, np.arange(24, 120), target[24:], sizes)


def test_corrected_mean_square_over_all_pairs_in_a_three_day_stratum():
    from itertools import combinations

    import numpy as np
    from hybrid_wind.monthly_estimates import corrected_mse, estimate

    y = np.zeros((72, 2))
    x = np.repeat([[0.0, 1.0], [2.0, 1.0], [4.0, 1.0]], 24, axis=0)
    q = []
    for a, b in combinations(range(3), 2):
        ix = np.r_[24 * a : 24 * (a + 1), 24 * b : 24 * (b + 1)]
        v, se, _ = estimate(y, y, ix, x[ix], np.array([3]))
        q.append(corrected_mse(v["bias"], se["bias"]))
    assert np.mean(q) == pytest.approx((x.mean(0) ** 2).mean())
    assert corrected_mse(np.zeros(1), np.ones(1)) < 0


def test_overlap_uses_start_day_and_rejects_partial_repeats():
    import numpy as np
    from hybrid_wind.monthly_overlap import match

    ends = np.arange("2019-01-03T01", "2019-01-05T01", dtype="datetime64[h]")
    selected = ["2019-01-04", "2019-10-06"]
    days, mask = match(ends, selected)
    assert days == selected[:1]
    np.testing.assert_array_equal(ends[mask], ends[-24:])
    for invalid in (ends[:-1], np.r_[ends, ends[-1]]):
        with pytest.raises(AssertionError):
            match(invalid, selected)
    with pytest.raises(ValueError):
        match(ends, ["2019-01-10"])


def test_point_vector_only_uses_direction_and_preserves_speed():
    import numpy as np
    from hybrid_wind.monthly_vectors import orient

    speed = np.array([[10.0, 0.0]])
    x = orient(speed, np.array([[3.0, -4.0]]), np.array([[4.0, 3.0]]))
    np.testing.assert_allclose(x, [[[10.0, 6.0, 8.0], [0.0, 0.0, 0.0]]])
    with pytest.raises(ValueError):
        orient(speed, speed, speed)


def test_omit_month_counts_start_times_and_preserves_site_denominators():
    import numpy as np
    from hybrid_wind.monthly_vectors import sensitivity

    times = np.array(
        ["2019-01-10T11", "2019-02-01T00", "2019-02-04T13", "2019-03-01T00"], dtype="datetime64[h]"
    )
    values = np.array([[1.0, 3.0], [3.0, np.nan], [-2.0, 1.0], [4.0, -3.0]])
    assert sensitivity(values, times) == dict(omit_min=0.0, omit_max=2.5)
    values[0, 1] = np.nan
    assert sensitivity(values, times) == {}


def test_linear_cancellation_uses_only_adjacent_hours_and_preserves_constant_wind():
    import numpy as np
    from hybrid_wind.monthly_turn import linear

    t = np.datetime64("2019-02-01T00") + np.array([0, 1, 2, 10, 11, 12])
    wind = np.ones((6, 2, 2))
    wind[:3, 0, 1] = [-6.0, 0.0, 6.0]
    ix, r = linear(t, wind)
    np.testing.assert_array_equal(ix, [1, 4])
    np.testing.assert_allclose(r[:, 1], 1)
    assert r[0, 0] == pytest.approx(1 / np.hypot(1, np.arange(-5, 6, 2) / 2).mean())
    assert r[1, 0] == pytest.approx(1)
    with pytest.raises(ValueError):
        linear(t[::-1], wind)
    with pytest.raises(ValueError):
        linear(t[1:5], wind[1:5])


def test_reflecting_the_endpoint_preserves_the_hourly_direction():
    import numpy as np
    import pandas as pd
    from hybrid_wind.turning_proxy import symmetric, predict

    a = np.array([0.0, 3.0, 3.0, 3.0])
    zero = a * 0
    b = np.array([0.0, 3.0, 3.0, 9.0])
    c = np.array([0.0, 0.0, 4.0, 0.0])
    r = symmetric(a, zero, b, c)
    np.testing.assert_allclose(r, [0.0, 1.0, 0.6, 0.5])
    np.testing.assert_allclose(symmetric(zero, -a, c, -b), r)
    table = pd.DataFrame(dict(speed=[1.0, 2.0], ratio=[0.7, 0.9]))
    np.testing.assert_allclose(predict(table, np.array([0.0, 1.5, 8.0])), [0.0, 0.8, 0.9])
    with pytest.raises(ValueError):
        symmetric(a, zero, b, c + np.nan)


def test_shorten_only_vector_components_and_preserve_paired_site_weights():
    import numpy as np
    import pandas as pd
    from hybrid_wind.turning_proxy import apply, lengths

    table = pd.DataFrame(dict(speed=[1.0, 2.0], ratio=[0.5, 0.75]))
    raw = np.array([[[5.0, 3.0, 4.0], [5.0, -3.0, 4.0]]] * 2)
    obs = raw.copy()
    obs[0, 1] = np.nan
    prediction = apply(table, raw, np.array([[1.0, 2.0], [1.0, 2.0]]))
    np.testing.assert_array_equal(prediction[..., 0], 5.0)
    np.testing.assert_array_equal(prediction[..., 1], [[1.5, -2.25]] * 2)
    rows = lengths(obs, dict(new=prediction), np.array([True, False]))
    assert rows[0]["bias"] == pytest.approx(-1.875)
    assert rows[1]["bias"] == pytest.approx(-2.5)
    assert rows[0]["n"] == 3
    with pytest.raises(ValueError):
        apply(table, prediction, np.ones((2, 2)))


def test_vector_period_requires_paired_missingness_and_finite_population_correction():
    import numpy as np
    from hybrid_wind.vector_period import correction

    base = np.ones((120, 2))
    base[0, 0] = np.nan
    ix = np.r_[0:48, 72:120]
    sampled = base[ix] + 2
    v, se, daily = correction(base, ix, sampled, np.array([2, 3]))
    np.testing.assert_allclose(v, 3.0)
    np.testing.assert_allclose(se, 0.0)
    assert daily.shape == (4, 2)
    sampled[0, 0] = 2
    with pytest.raises(AssertionError):
        correction(base, ix, sampled, np.array([2, 3]))


@pytest.mark.parametrize(
    "date,n,historical",
    [
        ("2023-01-10", 1, False),
        ("2023-01-04T00:30", 1, False),
        ("2023-01-04", 2, False),
        ("2023-01-04", 1, True),
        ("2019-01-04", 1, False),
        ("2023-12-31", 1, False),
    ],
)
def test_replication_rejects_unplanned_window(tmp_path, date, n, historical):
    from datetime import datetime
    from hybrid_wind.window_plan import request

    with pytest.raises(ValueError):
        request(tmp_path, datetime.fromisoformat(date), n, replication=True, historical=historical)


@pytest.mark.parametrize("day", ["2023-01-04", "2019-01-01", "2019-01-04"])
def test_reference_checks_date_station_order_and_support(monkeypatch, day):
    from hybrid_wind import season_score
    import numpy as np

    t = np.datetime64(day, "h") + np.arange(1, 25)
    d = dict(
        ending_utc=t,
        ids=np.array(["A", "B"]),
        counts=np.ones(24, int),
        obs=np.ones((24, 2)),
        mlwind=np.zeros((24, 2)),
        tpi=np.array([-51.0, 10.0]),
    )
    d["obs"][5, 0] = np.nan
    point = dict(ending=t, **{k: d[k].copy() for k in ("ids", "obs", "mlwind", "tpi")})

    def request(h, start, n, *, replication, opening):
        assert replication == (day == "2023-01-04")
        assert opening == (day == "2019-01-01")
        assert n == 1 and start.isoformat(timespec="hours") == day + "T00"
        return "A,B", [(day + "T00", "sha", ",".join(["1"] * 24))]

    monkeypatch.setattr(season_score, "observations", lambda h, day: d)
    monkeypatch.setattr(season_score, "request", request)
    _, sha, ix = season_score.reference(None, day, point)
    assert sha == "sha"
    np.testing.assert_array_equal(ix, np.arange(24))
    with pytest.raises(AssertionError):
        season_score.reference(None, day, dict(point, ids=point["ids"][::-1]))
    for bad in (t[::-1], t[:-1]):
        with pytest.raises(ValueError, match="point calendar"):
            season_score.reference(None, day, dict(point, ending=bad))
    with pytest.raises(AssertionError):
        season_score.reference(None, day, dict(point, obs=np.nan_to_num(point["obs"])))
    d["counts"][0] = 2
    with pytest.raises(AssertionError):
        season_score.reference(None, day, point)


def test_continuous_draw_requires_every_day_of_the_interval():
    import numpy as np
    from hybrid_wind.monthly_overlap import match
    from hybrid_wind.season_sample import CONTINUOUS

    ends = np.arange("2019-01-01T01", "2019-01-09T01", dtype="datetime64[h]")
    for days in CONTINUOUS.values():
        got, mask = match(ends, days, continuous=True)
        assert got == list(days)
        np.testing.assert_array_equal(ends[mask], ends[: 24 * len(days)])
        with pytest.raises(ValueError):
            match(ends[24:], days, continuous=True)
        with pytest.raises(ValueError):
            match(ends, days[::-1], continuous=True)


def test_archived_streams_use_only_the_verified_producers():
    from hybrid_wind.season_read import ARCHIVED, source
    from hybrid_wind.season_sample import CONTINUOUS
    from hybrid_wind.corridor_stream_sites import PAIR, NEW

    assert CONTINUOUS["week"] + tuple(sorted(ARCHIVED)) == tuple(
        f"2019-01-{i:02}" for i in range(1, 11)
    )
    for day, job, pin in [(8, 6036229, PAIR), (9, 6036230, PAIR), (10, 6036239, NEW)]:
        name = f"2019-01-{day:02}"
        assert source(name, job) == source(name) == pin
        with pytest.raises(ValueError):
            source(name, job + 1)


def test_midnight_checks_both_shifted_fields_and_remapped_vectors():
    import numpy as np
    from copy import deepcopy
    from hybrid_wind.season_chain import link

    def sample(hour, rev):
        meta = dict(
            first_hour=hour, inputs=["a"] * 30, hours=24, kind="bounded_trial", forcing="direct"
        )
        edges = dict(opening="e", closing="e")
        checked = [[meta, [rev, "hicar", "grid", "method"]], edges]
        return checked, rev, np.arange(48), np.zeros((2, 48)), np.zeros((2, 48))

    first, second = sample(1, "new"), sample(25, "old")
    link(first, second)
    for i in (0, 1, 27, 28, 29):
        bad = deepcopy(second)
        bad[0][0][0]["inputs"][i] = "b"
        with pytest.raises(ValueError):
            link(first, bad)
    for name in ("first_hour", "hours", "kind", "forcing"):
        bad = deepcopy(second)
        bad[0][0][0][name] = 0
        with pytest.raises(ValueError):
            link(first, bad)
    bad = deepcopy(second)
    bad[0][1]["opening"] = "different"
    with pytest.raises(ValueError):
        link(first, bad)
    second[3][1, 31] = 0.01
    with pytest.raises(AssertionError):
        link(first, second)


def test_direction_warning_is_based_on_models_only_and_excludes_calm_vectors():
    import numpy as np
    from hybrid_wind.direction_warning import errors, score

    obs = np.array([[[3, 3, 0], [4, 0, 4], [3, -3, 0], [4, 0, 0], [2, 1, 0], [3, 1, 0]]], float)
    rea = np.tile([3, 3, 0], (1, 6, 1))
    pred = np.array([[[2, -2, 0], [2, 2, 2], [3, -3, 0], [2, 2, 0], [2, 0, 2], [1, 0, 0]]])
    models = dict(rea=rea, projected=pred)
    eligible, good, flag, err = errors(obs, models, 2.5)
    assert eligible.sum() == 5 and good.sum() == 3
    np.testing.assert_array_equal(flag[0], [True, False, True, False, False, False])
    np.testing.assert_allclose(err["projected"][good], [180, 45, 0])
    rows = score("test", dict(measured=obs), np.ones(6, bool), models)
    (total,) = [
        r
        for r in rows
        if r["method"] == "projected" and r["turn"] == r["masts"] == "all" and r["threshold"] == 2.5
    ]
    assert total["reversed"] == total["misses_added"] == total["misses_fixed"] == 1
    assert total["dropped"] == 2
    pred = pred.astype(float)
    pred[0, 1, 2] = np.nan
    with pytest.raises(ValueError):
        errors(obs, dict(rea=rea, projected=pred), 2.5)


def test_direction_warning_matches_site_and_both_vector_lengths():
    import numpy as np
    from hybrid_wind.direction_warning import matched

    warn = np.array([[True, True], [False, False], [False, False], [False, False]])
    valid = np.ones_like(warn)
    angle = np.array([[135, 0], [0, 0], [120, 0], [145, 0]])
    raw = np.tile([3, 1.1, 0], (4, 2, 1))
    pred = raw.copy()
    pred[0, 1, 1] = 2.5
    raw[-1, 0, 1] = 1.5
    assert matched(valid, warn, angle, dict(rea=raw, projected=pred)) == dict(
        matched=1, matched_sites=1, matched_fraction=1, matched_control=0.5
    )


def test_vector_warning_uses_vector_length_and_reports_extra_turns():
    import numpy as np
    from hybrid_wind.direction_warning import score

    measured = np.tile([3, 3, 0], (1, 4, 1))
    projected = np.array([[[3, 0.5, 0], [3, -1, 0], [3, 1, 0], [3, -0.5, 0]]])
    rows = score(
        "test", dict(measured=measured), np.ones(4, bool), dict(rea=measured, projected=projected)
    )
    counts = {r["turn"]: (r["n"], r["reversed"]) for r in rows if r["method"] == "projected"}
    assert counts["weak"] == (2, 1)
    assert counts["large_only"] == (1, 1)
    assert counts["either"] == (3, 2)
    assert counts["neither"] == (1, 0)


def test_grid_warning_uses_nearest_parent_tiles_and_strict_boundaries():
    import numpy as np
    from hybrid_wind.direction_mask import warning

    u = np.ones((8, 12))
    v = np.zeros_like(u)
    east = np.array([[1.0, 1.0, -1.0], [0.0, 1.0, 0.0]])
    north = np.array([[0.0, 1.0, 0.0], [1.0, 0.0, 0.0]])
    u[0, 1] = 0.99
    v[1, 0] = 1.001
    v[1, 1] = -1
    expected = np.zeros_like(v, bool)
    expected[:, 8:] = expected[4:, :4] = True
    expected[0, 1] = expected[1, 0] = True
    np.testing.assert_array_equal(warning(u, v, east, north), expected)
    with pytest.raises(ValueError):
        warning(u, v, east.T, north.T)
    u[0, 0] = np.nan
    with pytest.raises(ValueError):
        warning(u, v, east, north)


def test_january_extension_reuses_verified_dates_and_keeps_control_pins():
    from hybrid_wind.season_sample import JANUARY_FILL, WINTER_WINDOWS
    from hybrid_wind.season_read import WINTER, ADDITIONAL, source

    assert source("2019-01-15") == ADDITIONAL
    assert source("2019-01-04") == ADDITIONAL
    for name, n in [("half", 15), ("through23", 23), ("january", 31)]:
        days = WINTER_WINDOWS[name]
        assert days == tuple(f"2019-01-{i:02}" for i in range(1, n + 1))
        assert [source(day) == WINTER for day in days] == [day in JANUARY_FILL for day in days]
    with pytest.raises(ValueError):
        source("2019-02-01")


def test_two_day_estimator_matches_census_over_all_pairs_with_missing_hours():
    import numpy as np
    from hybrid_wind.winter_estimates import exhaustive

    y = np.full((96, 2), 2.0)
    y[:24, 0] = np.nan
    y[50:62, 1] = np.nan
    proxy = np.ones_like(y)
    target = np.arange(96)[:, None] / 20 + np.zeros_like(y)
    a, b, (signed, hourly), (bias, loss) = exhaustive(y, target, proxy)
    assert list(zip(a, b)) == [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]
    np.testing.assert_allclose(signed[0], np.nanmean(target - y, axis=0))
    np.testing.assert_allclose(hourly[0], np.nanmean(abs(target - y), axis=0))
    np.testing.assert_allclose(bias.mean(0), signed[0])
    np.testing.assert_allclose(loss.mean(0), hourly[0])
    assert abs(bias).mean() > abs(signed).mean()
    with pytest.raises(ValueError):
        exhaustive(y[:-1], target[:-1], proxy[:-1])


def test_replacement_uses_all_hours_and_only_remaining_sampling_variance():
    from hybrid_wind.full_months import combine
    import numpy as np

    sizes = np.array([31, 28])
    n = 24 * sum(sizes)
    y = np.full((n, 2), 3.0)
    y[0:120, 0] = np.nan
    y[-8:, 1] = np.nan
    ref = np.full_like(y, 4.0)
    actual = np.arange(n)[:, None] / 300 + np.zeros_like(y)
    ix = (np.array([3, 14, 35, 39])[:, None] * 24 + np.arange(24)).ravel()
    v, se, _ = combine(y, ref, ix, actual[ix], actual[:744], sizes, 1)
    err = actual - y
    sample = ix[48:]
    delta = np.where(np.isfinite(y[sample]), actual[sample] - ref[sample], 0.0)
    expected = np.nansum(err[:744], 0) + np.nansum((ref - y)[744:], 0) + 14 * delta.sum(0)
    np.testing.assert_allclose(v["bias"], expected / np.isfinite(y).sum(0))
    assert (se["bias"] > 0).all()
    v, se, _ = combine(y, ref, ix, actual[ix], actual, sizes, 2)
    np.testing.assert_allclose(v["hourly_mae"], np.nanmean(abs(err), 0))
    np.testing.assert_allclose(v["bias"], np.nanmean(err, 0))
    np.testing.assert_array_equal(se["bias"], 0)
    with pytest.raises(ValueError):
        combine(y, ref, ix, actual[ix], actual[:-1], sizes, 2)
    with pytest.raises(AssertionError):
        combine(y, ref, ix, actual[ix] + 1, actual, sizes, 2)
