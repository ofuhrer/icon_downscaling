import numpy as np
import pytest

from hybrid_wind.corridor import horizon, relative, predictors, features
from hybrid_wind.flow_inputs import FIELDS


def test_channel_reversing_and_turning_wind():
    # East-west trough. Cross-valley views should lie above both along-valley views.
    y, x = np.indices((41, 41))
    mid = np.array([20.0])
    view = horizon(100 * abs(y - 20), mid, mid)
    u = np.array([[3.0], [-3.0], [0.0], [0.0]])
    v = np.array([[0.0], [0.0], [3.0], [0.0]])
    openness, asymmetry = relative(view, u, v)
    np.testing.assert_allclose(
        openness.ravel(), np.arctan(0.4) * np.array([1.0, 1.0, -1.0, 0.0]), atol=1e-12
    )
    np.testing.assert_allclose(asymmetry, 0, atol=1e-12)
    slope = horizon(50 * x, mid, mid)
    _, asymmetry = relative(slope, u, v)
    np.testing.assert_allclose(
        asymmetry.ravel(), 2 * np.arctan(0.2) * np.array([-1.0, 1.0, 0.0, 0.0]), atol=1e-12
    )
    with pytest.raises(ValueError):
        horizon(50 * x, np.array([3.0]), mid)


def test_features_use_no_station_identity_and_scalar_blind_to_rotation():
    y, x = np.indices((41, 41))
    mid = np.array([20.0, 20.0])
    table = horizon(50 * abs(y - 20), mid, mid)
    u = np.array([[0.0, 1.0], [1.0, 0.0]])
    f = {k: np.ones_like(u) for k in FIELDS}

    def values(direction):
        return features(
            np.ones_like(u),
            dict(f, U_10M_AV=direction, V_10M_AV=1 - direction),
            mid,
            mid,
            mid,
            table,
        )

    a, b = values(u), values(1 - u)
    np.testing.assert_array_equal(a, b[:, ::-1])
    for k in ("scalar", "aloft"):
        np.testing.assert_array_equal(predictors(a, k), predictors(b, k))
    assert np.any(predictors(a, "directional") != predictors(b, "directional"))
    with pytest.raises(ValueError):
        relative(table, u[:, :1], u)


def test_buffer_applies_to_every_target():
    from hybrid_wind.corridor_buffer import distant

    xy = np.array([[0.0, 0.0], [10000.0, 0.0], [10000.0, 20000.0]])
    target = np.array([[0.0, 0.0], [10000.0, 20001.0]])
    np.testing.assert_array_equal(distant(xy, target), [False, True, False])
    with pytest.raises(ValueError):
        distant(xy, target * float("nan"))


def test_portable_tree():
    from hybrid_wind.corridor_trees import evaluate

    trees = np.zeros((48, 13, 6))
    trees[:, 0, 4] = 1
    trees[0, 0] = [2, 5.0, 1, 2, 0, 0]
    trees[0, 1] = [0, 0, 0, 0, 1, -3.0]
    trees[0, 2] = [0, 0, 0, 0, 1, 0.125]
    model = np.array([0.25]), trees
    x = np.ones((1, 2, 11))
    x[0, :, 2] = [5.0, 5.1]
    np.testing.assert_array_equal(evaluate(model, x), [[0.0, 1.375]])
    rows = np.tile(x, (7, 5, 1))
    np.testing.assert_array_equal(evaluate(model, rows, workers=4), evaluate(model, rows))
    trees[0, 0, 2] = 0
    with pytest.raises(ValueError):
        evaluate(model, x)
    with pytest.raises(ValueError, match="bad tree depth"):
        evaluate(model, rows, workers=4)


def test_grid_rim_and_station_match():
    from hybrid_wind.corridor_grid import angles, selected

    j, i, w = selected((96, 100))
    assert np.all((w > 0) & (w <= 1))
    np.testing.assert_array_equal(w == 1, (j >= 40) & (j < 56) & (i >= 40) & (i < 60))
    dem = np.random.default_rng(3).normal(size=(96, 100)).astype("f4")
    take = np.array([4, 52, 490, 766])
    np.testing.assert_array_equal(angles(dem, j, i)[:, take], horizon(dem, i[take], j[take]))


def test_weather_boundaries():
    from hybrid_wind.corridor_domain import adjacent

    keep = np.ones((8, 8), bool)
    a = np.zeros(keep.shape)
    b = a.copy()
    b[:, 4:] = 2.0
    np.testing.assert_array_equal(adjacent(keep, a, b), [[96, 0, 0, 0, 0], [16, 0, 16, 0, 8]])
    keep[:, 3] = False
    assert adjacent(keep, a, b)[1, 2] == 0


def test_linear_wind_vectors_at_child_centres():
    from hybrid_wind.corridor_grid import linear_weather

    y, x = np.indices((265, 370), dtype="f4")

    def series(a):
        values = np.full((2, 2 + x.size), np.nan, dtype="f4")
        values[1, 2:] = a.ravel()
        return values

    fields = dict(
        U_10M_AV=series(2 * x - 3 * y),
        V_10M_AV=series(0 * x),
        U_ml71=series(x - 1.375),
        V_ml71=series(0 * y),
        U_10M=series(0 * x),
        V_10M=series(-np.ones_like(x)),
    )
    row, col = np.array([7, 8, 10]), np.array([7, 8, 100])
    wind, sector = linear_weather(fields, 1, 2, row, col)
    expected = 2 * (col - 1.5) / 4 - 3 * (row - 1.5) / 4
    np.testing.assert_array_equal(wind["U_10M_AV"], expected[None, :])
    np.testing.assert_array_equal(wind["WSPEED_10M_AV"], abs(expected)[None, :])
    assert wind["WSPEED_ml71"][0, 0] == 0
    np.testing.assert_array_equal(sector, [0, 0, 0])
    with pytest.raises(ValueError, match="out-of-domain"):
        linear_weather(fields, 1, 2, row * 0, col)
    with pytest.raises(ValueError, match="missing"):
        linear_weather(fields, 0, 2, row, col)


def test_phase_separates_boundary_and_midpoint():
    from hybrid_wind.corridor_domain import phase

    y, x = np.indices((12, 12))
    keep = np.ones_like(x, bool)
    np.testing.assert_array_equal(phase(keep, (x // 4 + y // 4) * 2), [2, 0, 0, 0])
    np.testing.assert_array_equal(phase(keep, ((x + 2) // 4 + (y + 2) // 4) * 3), [0, 0, 3, 0])
    keep[:, 4] = False
    np.testing.assert_array_equal(phase(keep, x + y), np.ones(4))
    with pytest.raises(ValueError):
        phase(keep & False, x)


def test_common_edge_baseline():
    from hybrid_wind.corridor_compare import delta, jumps

    edges = np.zeros((24, 2, 5))
    edges[:, 0, :3] = [3, 3, 3]
    edges[:, 1, :3] = [1, 2, 4]
    after = edges.copy()
    after[:, 1, 2] = 1.25
    assert delta(edges, after) == dict(
        original=1, replicated=3, linear=0.25, reduced_vs_replicated=24, reduced_vs_original=24
    )
    after[4, 1, 1] += 2
    with pytest.raises(AssertionError):
        delta(edges, after)
    with pytest.raises(ValueError):
        jumps(edges[:-1])


def test_paired_points_keep_equal_site_weights():
    from hybrid_wind.corridor_compare import paired_points

    d = dict(
        obs=np.array([[2.0, 1.0, np.nan], [np.nan, 1.0, np.nan]]),
        e=np.array([0, 1e5, 2e5]),
        n=np.zeros(3),
    )
    trial = np.ones((2, 3))
    point = trial + 1
    row = paired_points(d, trial, dict(point=point)).iloc[0]
    assert row.mae_change == 0 and row.sites_better == 1
    point[0, 0] = np.nan
    with pytest.raises(ValueError):
        paired_points(d, trial, dict(point=point))


def test_patch_offsets_and_component_cancellation():
    from hybrid_wind.corridor_patch import patches, jumps, smooth, LEVELS

    row, col, ix = patches(np.arange(40, 44), np.arange(47, 43, -1))
    assert len(ix) == 4
    np.testing.assert_array_equal(jumps(row // 4 + col // 4), np.tile([1, 0, 0, 0], (4, 1)))
    np.testing.assert_array_equal(jumps(row + col), np.ones((4, 4)))
    fields = {"WSPEED_p1h_10M_AV": np.array([[4.0, 2.0], [1.0, 3.0]])}
    for level in LEVELS:
        fields["U_" + level] = np.array([[-4.0, 4.0], [-4.0, 4.0]])
        fields["V_" + level] = np.zeros((2, 2))
        fields["WSPEED_" + level] = np.full((2, 2), 4.0)
    s = smooth(fields, np.array([[0.5], [0.5]]))
    assert s["WSPEED_10M_AV"][0] == 0 and s["WSPEED_p1h_10M_AV"][0] == 2.5


def test_full_weather_preserves_time_and_recomputes_sector():
    from hybrid_wind.corridor_national import interpolate
    from hybrid_wind.corridor_patch import LEVELS
    from hybrid_wind.history import predict

    keys = ["TIME"]
    fields = {0: np.ones((2, 1, 1))}
    for level in LEVELS:
        for prefix in ("U_", "V_", "WSPEED_"):
            a = np.zeros((2, 2, 3), dtype="f4")
            a[1] = [-5, 3, 11] if prefix == "U_" else 0
            fields[len(keys)] = a
            keys.append("NWP_" + prefix + level)
    table = np.broadcast_to(np.arange(72)[:, None, None], (72, 8, 12))
    z, az = interpolate(keys, fields, table, 1)
    assert 0 not in z
    np.testing.assert_array_equal(z[1][0, [0, 4, 11]], [-5, 0, 11])
    np.testing.assert_array_equal(z[3][0, [0, 4, 11]], [5, 0, 11])
    np.testing.assert_array_equal(az[0, [0, 11]], [18, 54])
    with pytest.raises(ValueError, match="isolated"):
        predict(None, None, None, None, weather_grid=interpolate)


def test_concurrent_weather_matches_serial_including_corners_and_lags():
    from hybrid_wind.corridor_national import interpolate
    from hybrid_wind.corridor_patch import VECTORS

    rng = np.random.default_rng(145)
    names = ["NWP_" + k for k in sorted(VECTORS | {"WSPEED_m1h_10M_AV", "CAPE_ML"})]
    data = {j: rng.normal(size=(2, 7, 9)).astype("f4") for j in range(len(names))}
    sx = rng.normal(size=(72, 28, 36)).astype("f4")
    reference, expected = interpolate(names, data, sx, 1)
    actual, exposure = interpolate(names, data, sx, 1, workers=4)
    np.testing.assert_array_equal(expected, exposure)
    assert reference.keys() == actual.keys()
    for j in reference:
        np.testing.assert_array_equal(reference[j], actual[j])
    data[names.index("NWP_CAPE_ML")][1, -1, -1] = np.nan
    with pytest.raises(ValueError, match="missing interpolated"):
        interpolate(names, data, sx, 1, workers=4)


def test_trial_limits_round_trip(tmp_path):
    import netCDF4 as nc
    from hybrid_wind.corridor_national import pack
    from hybrid_wind.produce import digest

    (tmp_path / "result").mkdir()
    wind = tmp_path / "result/wind.nc"
    with nc.Dataset(wind, "w") as f:
        f.epsg = 2056
        for name, n in (("time", 1), ("x", 3), ("y", 2), ("bounds", 2)):
            f.createDimension(name, n)
        for name, n in (("x", 3), ("y", 2)):
            f.createVariable(name, "f8", name)[:] = np.arange(n)
        t = f.createVariable("time", "i4", "time")
        t.calendar = "proleptic_gregorian"
        t.units = "hours since 2005-01-01 00:00:00 UTC"
        t[:] = 2
        f.createVariable("time_bounds", "i4", ("time", "bounds"))[:] = [[1, 2]]
        for name in ("context_count", "lag_fill"):
            f.createVariable(name, "i4", "time")[:] = 1
        f.createVariable("station_support", "f4", ("y", "x"))[:] = [[1, 1, 0], [0, 1, 1]]
        f.createVariable("speed", "f4", ("time", "y", "x"))[:] = np.arange(6).reshape((1, 2, 3))
    wind.with_suffix(".nc.ready").write_text(digest(wind))
    np.savez(
        tmp_path / "sample.npz",
        product_sha=digest(wind),
        weather="all",
        target_sha="a" * 64,
        ending_utc=[2],
        trial_speed=[[5.0, 1.0]],
    )
    a = np.ones((1, 2, 3))
    pack(
        tmp_path,
        dict(conditional=3 * a, lower=1.002 * a, upper=4.001 * a),
        np.array([1, 0]),
        np.array([2, 1]),
        "{}",
    )
    with np.load(tmp_path / "evidence.npz") as f:
        np.testing.assert_allclose(f["bounds"], [[[1.0, 0.0]], [[6.005, 4.005]]])


def test_interpolated_packed_limits_reject_inward_rounding():
    from hybrid_wind.corridor_national_score import compare_bounds

    a = np.ones((1, 2))
    sample = dict(
        lower=1.002 * a,
        upper=4.001 * a,
        conditional=3 * a,
        bounds=np.array([[[1.0, 0.0]], [[6.005, 4.005]]]),
    )
    x = np.array([[5.0, 1.0]])
    np.testing.assert_allclose(compare_bounds(sample, x), [[[1.002, 0.0]], [[6.001, 4.001]]])
    sample["bounds"][1, 0, 0] = 6.0
    with pytest.raises(ValueError, match="rounded"):
        compare_bounds(sample, x)


def test_direction_discontinuity_at_constant_speed():
    from hybrid_wind.corridor_domain import adjacent

    keep = np.ones((8, 8), bool)
    u = np.ones(keep.shape)
    u[:, 4:] = -1
    v = np.zeros_like(u)
    vec = np.stack([u, v], -1)
    edges = adjacent(keep, vec, vec, vector=True)
    np.testing.assert_array_equal(edges, [[96, 0, 0, 0, 0], [16, 16, 16, 8, 8]])
    with pytest.raises(ValueError):
        adjacent(keep, u, u, vector=True)


def test_gp_only_uses_identical_interpolated_field_and_taper():
    from hybrid_wind.corridor_baseline import plain_target
    from hybrid_wind.produce import bounded_target

    gp = np.arange(12, dtype="f4").reshape(3, 2, 2)
    support = np.array([[0, 0.5], [1, 1]])
    source = dict(
        conditioning="bounded_trial",
        weather="all",
        speed_m_s=gp,
        conditional=gp + 5,
        support=support,
        domain_sha256="domain",
        reference_posterior_sha256="reference",
        context=["A"],
        lag_fill=np.zeros(3),
        context_count=np.ones(3),
        ending_utc=np.arange(3),
    )
    target = plain_target(source, np.array([1]))
    np.testing.assert_array_equal(target["speed_m_s"], gp[1:2])
    np.testing.assert_array_equal(target["support"], support)
    assert target["conditioning"] == "conditional_trial" and "conditional" not in target
    x = target["speed_m_s"][0]
    np.testing.assert_array_equal(bounded_target(x * 2, x, x), x)
    with pytest.raises(ValueError):
        plain_target(dict(source, weather="linear"), np.arange(3))


def test_compare_gp_edges_on_same_side_of_boundary():
    from hybrid_wind.corridor_baseline_score import boundaries

    audit = np.array([[[6, 3, 6, 0, 0], [2, 1, 3, 0, 1]]], float)
    trial = audit.copy()
    trial[0, 0, 1] = 5.25
    np.testing.assert_array_equal(boundaries(trial, audit), [[-0.375, 0.5]])
    trial[0, 0, 2] += 1
    with pytest.raises(AssertionError):
        boundaries(trial, audit)


def test_transfer_requires_original_gp_and_matching_hours(tmp_path):
    from hybrid_wind.corridor_transfer_score import verify, SELECTION, MODEL, TREES, REV, VARIANTS

    x = np.ones((24, 3, 2, 48))
    ids = np.arange(48)
    ends = np.arange(24)
    path = tmp_path / "sample.npz"
    np.savez(
        path,
        speed=x,
        ids=ids,
        ending_utc=ends,
        samples=["sha"],
        selection=SELECTION,
        model=MODEL,
        table=TREES,
        revision=REV,
        variants=VARIANTS,
    )
    ref = dict(gp=x[:, 0, 0], ids=ids, ending_utc=ends)
    np.testing.assert_array_equal(verify(path, ref, ["sha"]), x)
    for change in [dict(gp=x[:, 0, 0] + 1), dict(ending_utc=ends + 1), dict(ids=ids[::-1])]:
        with pytest.raises(AssertionError):
            verify(path, dict(ref, **change), ["sha"])


def test_retro_rank_at_reporting_hours_within_each_site():
    from hybrid_wind.corridor_transfer_score import strong

    obs = np.array([[9, 1], [np.nan, 12], [8, 4]])
    speed = np.array([[2, 7], [30, 6], [1, 5]])
    stats = strong(obs, speed)
    assert stats == dict(hindsight_hits=1, observed_strong=10.5, estimated_strong=4)
    assert np.isnan(strong(obs * 0, speed)["estimated_strong"])
    with pytest.raises(ValueError):
        strong(obs, -speed)


def test_new_2019_day_requires_independent_cell_check():
    from hybrid_wind.corridor_national import run
    from hybrid_wind.corridor_window import compare_targets

    with pytest.raises(ValueError, match="independent"):
        run(None, "2019-01-09", "day", case=(1, 2, "table", "abc"))
    values = np.arange(96).reshape(1, 2, 48)
    sample = dict(speed=values[:, 0], conditional=values[:, 1])
    np.testing.assert_array_equal(compare_targets(sample, values), [0, 0])
    with pytest.raises(AssertionError):
        compare_targets(sample, values[:, ::-1])


def test_projected_window_checks_both_midnight_inputs():
    from hybrid_wind.corridor_window_audit import midnight, START, HOUR

    left = dict(
        first_hour=1, inputs=list(range(30)), hours=24, kind="bounded_trial", forcing="direct"
    )
    right = dict(left, first_hour=25, inputs=left["inputs"].copy())
    right["inputs"][1] = left["inputs"][25]
    previous = ((left, "same"), {"closing": "checked"})

    def check(opening):
        midnight(previous, ((right, "same"), {"opening": opening}), START + 24 * HOUR)

    check("checked")
    with pytest.raises(ValueError, match="predictors"):
        check("other")
    right["inputs"][1] = 9
    with pytest.raises(ValueError, match="incompatible"):
        check("checked")


def test_directional_restart_rejects_old_or_partial_state(tmp_path):
    from hybrid_wind.corridor_maps import checked_maps, identity, MODEL, STATIC
    from hybrid_wind.checkpoint import restore, store
    from hybrid_wind.history import predict

    key = [
        "weather",
        "stations",
        MODEL,
        STATIC,
        "exposure",
        "source",
        "observed",
        "joint-v1",
        "table",
        "expanded",
    ]
    checkpoint = identity(key, "1" * 40, compact=False)
    payload = np.ones((5, 3, 4), dtype="f4")
    payload[2] = 0
    when = np.datetime64("2019-01-09T01", "s")
    store(tmp_path, when, checkpoint, checked_maps(payload))
    np.testing.assert_array_equal(restore(tmp_path, when, checkpoint, payload.shape), payload)
    for wrong in (key, identity(key, "2" * 40), identity(key, "1" * 40, compact=True)):
        with pytest.raises(ValueError, match="identity"):
            restore(tmp_path, when, wrong, payload.shape)
    with pytest.raises(ValueError):
        checked_maps(payload[:4])
    payload[-1, 0, 0] = np.nan
    with pytest.raises(ValueError):
        checked_maps(payload)
    with pytest.raises(ValueError, match="joint inference"):
        predict(None, None, None, None, directional_trees=tmp_path)


def test_rim_and_national_update_have_same_taper():
    from hybrid_wind.corridor_maps import rim
    from hybrid_wind.corridor_grid import selected

    shape = (129, 150)
    row, col, weight = rim(shape)
    taper = np.ones(shape)
    taper[row, col] = weight
    j, i, w = selected(shape)
    target = np.zeros(shape)
    target[j, i] = w
    np.testing.assert_array_equal(taper, target)


def test_parent_rim_preserves_predictor_batch_size():
    from hybrid_wind.corridor_maps import rim_prediction, rim

    shape = (129, 128)
    j, i, _ = rim(shape)
    sizes = []

    class GP:
        def predict(self, context, x, *, rows):
            sizes.append(len(x))
            np.testing.assert_array_equal(x[rows, 0] % 4096, rows)
            return (x[rows, 0],)

    x = (j * shape[1] + i)[:, None]
    np.testing.assert_array_equal(rim_prediction(GP(), None, x, j, i, shape), x[:, 0])
    assert sizes[-1] == 128 and set(sizes[:-1]) == {4096}
    with pytest.raises(ValueError, match="incomplete"):
        rim_prediction(GP(), None, x[:-1], j[:-1], i[:-1], shape)


def test_compact_strip_preserves_cells_and_rejects_different_roundoff():
    from hybrid_wind.corridor_maps import rim_prediction, rim

    shape = (1060, 1480)
    j, i, _ = rim(shape)
    x = (j * shape[1] + i).astype("f4")[:, None]
    lengths = []

    class GP:
        def encode(self, mat):
            return mat[:, 0], mat

        def predict(self, context, mat, *, rows):
            lengths.append(len(mat))
            return (mat[rows, 0],)

    result = rim_prediction(GP(), None, x, j, i, shape, compact=True)
    np.testing.assert_array_equal(result, x[:, 0])
    assert lengths.count(32 * 88) == 29 and lengths[-1] == 4 * 1480

    class Drift(GP):
        def encode(self, mat):
            return mat[:, 0], mat + len(mat)

    with pytest.raises(ValueError, match="changed the encoder"):
        rim_prediction(Drift(), None, x, j, i, shape, compact=True)


def test_directional_window_is_aligned_and_bounded():
    from hybrid_wind.history import directional_hours, predict

    assert list(directional_hours((23, 1), 24)) == [23]
    assert list(directional_hours(None, 24)) == list(range(24))
    for window in [(24, 1), (-1, 1), (23, 2), (1, 0)]:
        with pytest.raises(ValueError):
            directional_hours(window, 24)
    with pytest.raises(ValueError, match="matching predictors"):
        predict(None, None, None, None, directional_window=(0, 1))
