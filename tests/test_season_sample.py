import pytest
from hybrid_wind.season_sample import WAVES, PILOTS, planned


def test_frozen_draws_and_cpu_control():
    assert WAVES == (
        ("2019-02-05", "2019-05-16", "2019-08-10", "2019-11-30"),
        ("2019-02-09", "2019-05-14", "2019-08-31", "2019-11-06"),
    )
    assert len(PILOTS) == 9
    for day in PILOTS:
        planned(day + "T00")
    for invalid in (
        "2019-01-08T00",
        "2019-02-05T12",
        "2019-02-05",
        "2019-05-17T00",
        "2020-11-30T00",
    ):
        with pytest.raises(ValueError):
            planned(invalid)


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
