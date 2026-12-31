import numpy as np
import pytest

from hybrid_wind.corridor_shear import shear


def test_two_level_contrast_orientation_and_calm_damping():
    when = np.arange(2)
    u = np.array([[4, 4, 4], [0, 0.5, 0]], float)
    v = np.zeros_like(u)
    a = np.array([[8, 0, -4], [0, 0.5, 0]], float)
    b = np.array([[0, -3, 0], [0, 0, 4]], float)

    def trial(u, v, a, b):
        return shear(when, dict(U_10M_AV=u, V_10M_AV=v, U_ml71=a, V_ml71=b))

    result = trial(u, v, a, b)
    np.testing.assert_allclose(result[0], [[4, -1 / 3, 1, 0], [5, 1 / 7, 0, -1], [8, 0, -1, 0]])
    np.testing.assert_allclose(result[1], [[0, 0, 0, 0], [0, 0, 0.25, 0], [4, -1, 0, 0]])
    np.testing.assert_array_equal(result, trial(-v, u, -b, a))
    with pytest.raises(ValueError):
        trial(u, v, a, b[:, :1])
    a[0, 0] = np.nan
    with pytest.raises(ValueError):
        trial(u, v, a, b)


def test_release_is_bounded_tapers_and_never_uses_observations():
    from hybrid_wind.valley_flow import alternatives

    u = np.array([[10.0, 10.0, 10.0, 10.0, 10.0, 6.0, 4.0, 10.0]])
    a = np.array([[9.0, 20.0, -10.0, 10.0, 10.0, 6.0, 4.0, 10.0]])
    v = np.zeros_like(u)
    center = np.full_like(u, 2.0)
    center[0, -1] = 12
    tpi = np.array([-51.0, -51.0, -51.0, -25.0, 0.0, -51.0, -51.0, -51.0])
    out, _, _ = alternatives(center, u, tpi, u, v, a, v)
    np.testing.assert_allclose(out["coherent"], [[10, 2, 2, 6, 2, 4, 2, 12]])
    np.testing.assert_allclose(out["remainder"], [[2, 10, 10, 2, 2, 2, 2, 12]])
    np.testing.assert_allclose(out["coherent"] + out["remainder"], out["unrestricted"] + center)
    with pytest.raises(ValueError):
        alternatives(center, u, tpi[1:], u, v, a, v)


def test_fast_sample_respects_time_site_and_input_gaps():
    from hybrid_wind.valley_probability import sample

    x = np.ones((3, 3, 15))
    x[..., 1] = [4, 5, 6]
    x[2, 1:, 0] = np.nan
    x[0, :, 2] = [0, 1, 2]
    y = np.array([[12, 8, 9], [9, 11, 11], [9, 12, 13]], float)
    z, label = sample(x, y, np.array([True, False, True]))
    np.testing.assert_array_equal(z[:, 2], [1, 2])
    np.testing.assert_array_equal(label, [False, True])
    with pytest.raises(ValueError):
        sample(x, y, np.array([False, False, True]))


def test_probability_gate_changes_only_upward_increments_and_is_continuous():
    from hybrid_wind.valley_probability import release

    raw = np.array([[10, 10, 10, 10, 6, 10, 10, 10]], float)
    tpi = np.array([-60, -60, -60, -60, -60, -25, 0, -60])
    center = np.full_like(raw, 2.0)
    center[0, -1] = 12
    p = np.array([[0, 0.25, 0.5, 0.75, 1, 1, 1, 1]])
    np.testing.assert_allclose(release(center, raw, tpi, p), [[2, 2, 6, 10, 4, 6, 2, 12]])
    with pytest.raises(ValueError):
        release(center, raw, tpi, p + 1)


def test_convex_speed_ceiling_bound_with_calm_endpoint_and_turn():
    from hybrid_wind.valley_ceiling import limits
    from hybrid_wind.hicar_atlas import replay

    uv = np.array([[[0.0, 13.0], [0.0, 0.0]], [[2.0, -8.0], [3.0, 1.0]], [[1.0, 5.0], [-2.0, 2.0]]])
    args = (
        uv,
        np.array([0.25, 0.75]),
        np.array([[5.0, 7.0], [24.0, 25.0]]),
        np.array([0.9999999, 1.0]),
    )
    lo = np.array([[1.0, 3.0], [2.0, 1.0]])
    hi = np.array([[4.0, 5.0], [13.0, 6.0]])
    ref = limits(*args, (lo + hi) / 2, hi, lo, lo)
    for weight in np.linspace(0, 1, 11):
        trial = replay(*args, lo + (hi - lo) * weight)
        assert (trial <= ref["any_target"] + 1e-10).all()
    assert ref["any_target"][0, 1] == ref["background"][0, 1]
    with pytest.raises(ValueError):
        limits(*args, hi + 1, hi, lo, lo)


def test_wind_level_interpolation_skips_prefix_and_preserves_components():
    from hybrid_wind.valley_levels import sample, LEVELS

    a = np.tile([999.0, 986.0, 0.0, 4.0, 8.0, 12.0], (24, 1))
    fields = {
        "NWP_" + k + level: a * (i + 1) * sign
        for i, level in enumerate(LEVELS)
        for k, sign in [("U_", 1), ("V_", -1)]
    }
    values = sample(fields, np.array([2, 4]), np.array([3, 5]), 2, (2, 2))
    assert values.shape == (24, 2, 3, 2)
    np.testing.assert_allclose(values[0, :, 0, 0], [2.5, 8.5])
    np.testing.assert_allclose(values[1, :, 2, 1], [-7.5, -25.5])
    with pytest.raises(ValueError):
        sample(fields, np.array([0]), np.array([4]), 2, (2, 2))


def test_signal_excludes_missing_observations_and_already_reachable_hours():
    from hybrid_wind.valley_signal import counts

    y = np.array([[10.0, 9.0, 8.0, 10.0, np.nan, 10.0]])
    ceiling = np.array([[8.0, 8.1, 7.0, 4.0, 4.0, 8.0]])
    uv = np.zeros((*y.shape, 3, 2))
    uv[..., 2, 0] = [16.0, 20.0, 20.0, 17.0, 20.0, 7.0]
    uv[..., 1, 1] = [9.0, 20.0, 0.0, 0.0, 20.0, 9.0]
    result = {r["level"]: r for r in counts(y, ceiling, uv)}
    assert result["ml71"] == dict(level="ml71", cases=4, events=3, hits=2, false=1)
    assert result["both"]["hits"] == 1
    assert result["either"]["hits"] == 3
    assert result["half71"]["hits"] == 1 and result["half71"]["false"] == 1


def test_annual_controls_are_nested_and_hicar_requires_matched_hours():
    from hybrid_wind.valley_signal import gap_counts

    y = np.array([10.0, 9.0, 9.0, 10.0, 8.0, np.nan])
    surface = np.array([8.0, 9.0, 3.0, 4.0, 7.0, 7.0])
    upper = np.array([7.0, 6.0, 9.0, 8.0, 2.0, 8.0])
    hicar = np.array([10.0, 10.0, 9.0, 6.0, 9.0, np.nan])
    flags = gap_counts(y, surface, upper, hicar)
    assert {k: int(v.sum()) for k, v in flags.items()} == dict(
        reports=5,
        strong=4,
        surface_gap=3,
        also_aloft=2,
        upper_false=0,
        hicar_recovers=1,
        hicar_false=1,
    )
    assert "hicar_recovers" not in gap_counts(y, surface, upper)
    hicar[3] = np.nan
    with pytest.raises(ValueError):
        gap_counts(y, surface, upper, hicar)
