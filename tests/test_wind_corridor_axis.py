import numpy as np
import pytest

from hybrid_wind.corridor_axis import reference, augment, subset


def wind(u, v):
    u, v = np.array(u, float)[:, None], np.array(v, float)[:, None]
    return dict(U_10M_AV=u, V_10M_AV=v, U_ml71=-2 * v, V_ml71=2 * u, WSPEED_10M_AV=np.hypot(u, v))


def extra(w, train):
    x = np.zeros((*w["U_ml71"].shape, 11), "f4")
    x[..., 1] = w["WSPEED_10M_AV"]
    return augment(x, w, reference(w, np.array(train)))[:, 0, 11:]


def test_bidirectional_axis_and_excluded_weather():
    w = wind([2, -2, 0, 0, 0.5], [0, 0, 500, 0, 0])
    v = extra(w, [True, True, False, False, False])
    np.testing.assert_allclose(v[:, 0], 2)
    np.testing.assert_allclose(v[:, 1], 0.5)
    np.testing.assert_allclose(v[:, 2], [1, 1, 250, 0, 0.25])
    np.testing.assert_allclose(v[:, 3], 1)
    np.testing.assert_allclose(v[:, 4], [1, 1, -1, 0, 0.25])
    np.testing.assert_allclose(v[:, 5], [-1, -1, 1, 0, -1])


def test_isotropy_rotation_and_energy_weight():
    train = [True, True]
    w = wind([1, 0], [0, 1])
    np.testing.assert_equal(extra(w, train)[:, 3:], 0)
    v = extra(wind([3, 0], [0, 1]), train)
    np.testing.assert_allclose(v[:, 4], [0.8, -0.8])
    rotated = wind([3, -1], [3, 1])
    rotated = {k: a / np.sqrt(2) for k, a in rotated.items()}
    np.testing.assert_allclose(extra(rotated, train), v, atol=1e-6)


def test_incomplete_or_invalid_input():
    w = wind([0, 1, np.nan], [0, 1, 1])
    for train in ([True, False, False], [False] * 3, [True] * 3, [0, 1, 1]):
        with pytest.raises(ValueError):
            reference(w, np.array(train))
    f = subset(w, np.array([False, True, False]), slice(None))
    with pytest.raises(ValueError, match="misaligned wind"):
        augment(np.ones((1, 1, 11)), f, np.ones((2, 4)))
    with pytest.raises(ValueError, match="missing wind"):
        extra(w, [False, True, False])


def test_missing_hours_and_two_site_influence():
    from hybrid_wind.pass_means import sensitivity

    sites = np.array(["CHA", "A", "PIL", "B"])
    tpi = np.array([100, -100, 100, 0])
    obs = np.array([[9, 7, 0, np.nan], [4, 10, 0, 9], [6, 8, 4, 1.0]])
    speed = np.array([[7, 9, 0, 20], [6, 8, 10, 9], [2, 8, 4, 1.0]])
    df = sensitivity(sites, tpi, obs, {"original": speed}).set_index("group")
    # CHA ranks the event first but never exceeds 8. PIL has one false alarm.
    assert df.loc["pair", ["hits", "false", "rank_hits"]].tolist() == [0, 1, 1]
    assert df.loc["others", ["hits", "false", "rank_hits"]].tolist() == [1, 1, 1]
    assert df.loc["valley", "rank_hits"] == 0
    assert df.loc["all", "n"] == 11
    with pytest.raises(ValueError, match="missing or duplicate"):
        sensitivity(sites[::-1][:3], tpi[:3], obs[:, :3], {"original": speed[:, :3]})
    speed[0, 1] = np.nan
    with pytest.raises(ValueError, match="invalid speed"):
        sensitivity(sites, tpi, obs, {"original": speed})


def test_axis_replay_uses_ready_marker_and_digest(tmp_path, monkeypatch):
    from hybrid_wind import pass_means
    from hybrid_wind.replay import save

    target = tmp_path / "axis-3032bb7/transfer/axis-2019.npz"
    target.parent.mkdir(parents=True)
    obs = np.ones((2, 3))
    d = dict(
        ids=np.array(["CHA", "PIL", "A"]),
        ending_utc=np.arange(2),
        obs=obs,
        tpi=np.array([100, 100, -100]),
    )
    save(target, ids=d["ids"], ending=d["ending_utc"], obs=obs, original=obs, axis=obs, scale=obs)
    monkeypatch.chdir(tmp_path)
    trial = dict(original=obs)

    def add():
        pass_means.add_axis(tmp_path, 2019, d, obs > 0, trial)

    with pytest.raises(ValueError, match="changed axis"):
        add()
    monkeypatch.setitem(pass_means.AXIS, 2019, pass_means.digest(target))
    add()
    assert set(trial) == {"original", "axis", "scale"}
    target.with_suffix(".npz.ready").rename(tmp_path / "missing")
    with pytest.raises(ValueError, match="changed axis"):
        add()
