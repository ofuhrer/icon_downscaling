import numpy as np
from hybrid_wind.network_projection import summaries, stages
from types import SimpleNamespace


def test_same_groups_and_distinct_effects():
    s = np.array([[5.0, 9.0], [7.0, 15.0]])
    v = np.array([[9.0, 8.0], [7.0, 4.0]])
    base = (s, s, s, s, np.stack([s, s, 0 * s], -1))
    other = (s, s + 2, v, s + 1, np.stack([v, 0 * v, v], -1))
    full, high, low, strong = summaries(base, other, np.array([[-60, 90], [0, 0]]), s < 10)
    assert full[0] == 3 and full[1] == 0 and full[2] == 6 and full[4] == 3
    assert full[5] == 5 and full[6] == 3
    assert tuple(full[-3:]) == (1, 1, 1)
    np.testing.assert_equal(strong, high)
    assert low[0] == 1 and low[7] == np.hypot(5, 9)


def test_update_damps_calm_and_respects_rim():
    z = np.zeros((2, 3))
    mesh = SimpleNamespace(mix=z, agl=np.stack([z + 10, z + 30]))
    dom = SimpleNamespace(mesh=mesh, rotation=(z, z + 1))
    u = np.array([[0.0, 1.0, 4.0], [2.0, 3.0, 4.0]])
    pair = np.stack([np.stack([u, z])] * 2)
    target, tapered, before = stages(dom, pair, u, z + 5, z + 5, (u != 1).astype(float))
    np.testing.assert_allclose(target, 5)
    assert before[0, 0] == 0 and before[0, 1] == 1
    np.testing.assert_allclose(before, u + 0.75 * (tapered - u) * u / np.hypot(u, 0.5))


def test_projection_metrics_pool_cells_and_hold_stations_equal():
    from hybrid_wind.network_projection_score import summarize
    from hybrid_wind.network_projection import NAMES

    obs = np.array([[1.0, 3.0, 4.0], [2.0, np.nan, 4.0]])
    wind = np.nan_to_num(obs)
    uv = np.stack([wind, wind, 0 * wind], -1)
    p = dict(
        ids=np.array(["a", "b", "c"]),
        tpi=np.array([100.0, 0.0, -100.0]),
        obs=obs,
        measured=uv,
        blend=wind,
        rea=wind,
        mlwind=wind,
    )
    for name in NAMES:
        p[name + "_winds"] = uv.copy()
        p[name + "_limits"] = np.stack([0 * wind, wind + 5], 1)
        p[name + "_sites"] = np.zeros((2, 4, 3))
        p[name + "_totals"] = np.zeros((2, 4, 11))
        p[name + "_totals"][:, 0, 0] = 1372000
    p["early_winds"][0, 1, 0] += 1
    p["early_totals"][:, 0, 5] = 137200
    scores, grid, sites, limits = summarize("pair", p)
    assert scores.query("group=='all' and method=='early'").mae.item() == 1 / 3
    assert grid.query("method=='early'").projected.item() == 0.1
    assert sites.query("method=='early' and site=='b'").signed.item() == 0.5
    assert (limits["count"] == 5).all()


def test_repeat_checks_count_axis_and_cell_sums():
    import pytest
    from hybrid_wind.network_projection_response import repeat

    time = np.arange("2019-01-01T01", "2019-01-01T04", dtype="datetime64[h]")
    full = dict(
        ending=time,
        ids=np.array(["a"]),
        counts=np.arange(9).reshape(3, 3),
        early_totals=np.arange(33).reshape(3, 11),
    )
    short = dict(
        ending=time[1:2],
        ids=full["ids"],
        counts=full["counts"][:, 1:2],
        early_totals=full["early_totals"][1:2],
    )
    repeat(short, full)
    with pytest.raises(AssertionError):
        repeat(dict(short, early_totals=short["early_totals"] + 1), full)
    with pytest.raises(AssertionError):
        repeat(dict(short, counts=short["counts"] + 1), full)


def test_context_keeps_hour_and_excludes_incomplete_blocks():
    from hybrid_wind.network_projection_response import block_context
    import pytest

    data = np.full((70, 2), -10.0)
    data[20:24] = 3
    data[44:48] = 1
    result = block_context(data, np.arange(44, 48))
    assert result["days"] == 2 and result["percentile"] == 50
    assert result["selected"] == 1 and result["median"] == 2
    with pytest.raises(ValueError):
        block_context(data, np.array([21, 23]))
