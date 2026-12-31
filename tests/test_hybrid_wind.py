import numpy as np
import pytest
from hybrid_wind.solver import Flux, Terrain, Wind, project


def test_projection():
    r = np.random.default_rng(1)
    f = Flux(r.normal(size=(6, 9, 8)), r.normal(size=(6, 10, 7)), r.normal(size=(7, 9, 7)))
    f.z[0] = 0
    dz = r.uniform(15, 75, (6, 9, 7))
    b = project(f, dz, 250)
    np.testing.assert_allclose(b.residual(), 0, atol=1e-11)
    np.testing.assert_array_equal(b.z[0], 0)
    np.testing.assert_array_equal(b.x[:, :, [0, -1]], f.x[:, :, [0, -1]])
    np.testing.assert_array_equal(b.y[:, [0, -1]], f.y[:, [0, -1]])
    twice = project(b, dz, 250)
    for k in "xyz":
        np.testing.assert_allclose(getattr(twice, k), getattr(b, k), atol=1e-11)
    f.z[0] = 0.1
    with pytest.raises(ValueError):
        project(f, dz, 250)


def test_uniform_slope_and_speed_conditioning():
    k, j, i = np.indices((6, 9, 7))
    z = k * 20.0 + i * 50.0
    mesh = Terrain(z, z[:-1] + 10, 250)
    a = np.ones_like(mesh.dz)
    w = Wind(5 * a, 2 * a, a, 1.1 * a)
    out, flux = mesh.balance(w)
    for k in "uvw":
        np.testing.assert_allclose(getattr(out, k), getattr(w, k), atol=1e-12)
    np.testing.assert_allclose(flux.z, 0, atol=1e-12)
    new, flux = mesh.balance(w, 3 * a[0], 0.75)
    assert np.all(np.hypot(*mesh.at10(new)) < np.hypot(*mesh.at10(w)))
    np.testing.assert_allclose(flux.residual(), 0, atol=1e-12)
    with pytest.raises(ValueError):
        mesh.balance(w, a[0] * np.nan, 0.75)


def test_opposing_winds_do_not_cancel_scalar_speed():
    from hybrid_wind.analysis import Domain

    z = np.broadcast_to(np.arange(5)[:, None, None] * 20.0, (5, 7, 9))
    mesh = Terrain(z, z[:-1] + 10, 250)
    d = Domain.__new__(Domain)
    d.mesh = mesh
    a = np.ones_like(mesh.dz)
    d.rotation = (a[0] * 0, a[0])
    left = Wind(3 * a, 4 * a, 0 * a, a)
    right = Wind(-3 * a, -4 * a, 0 * a, a)
    out = d.hour(left, right)
    np.testing.assert_allclose(out["speed"], 5)
    np.testing.assert_allclose(out["u"], 0)
    np.testing.assert_allclose(out["v"], 0)
    with pytest.raises(ValueError):
        d.hour(left, right, np.full((1, 9), 1.0), 0.75)
    with pytest.raises(ValueError):
        d.hour(left, right, np.full((7, 9), np.nan), 0.75)


def test_incremental_reconstruction_preserves_face_solution():
    k, j, i = np.indices((5, 9, 7))
    z = k * 20.0
    mesh = Terrain(z, z[:-1] + 10, 250)
    a = np.ones_like(mesh.dz)
    # Use a smooth speed fluctuation, then compare its two reconstructions.
    w = Wind((i[:-1] - 3) ** 2 * a / 10, a * 0, a * 0, a)
    out, flux = mesh.balance(w, increments=True)
    np.testing.assert_allclose(flux.residual(), 0, atol=1e-12)
    base, other = mesh.balance(w)
    for name in "xyz":
        np.testing.assert_array_equal(getattr(flux, name), getattr(other, name))
    np.testing.assert_allclose(base.u[:, :, 1:-1] - out.u[:, :, 1:-1], 0.05, atol=1e-12)


def test_calendar():
    from datetime import datetime
    from hybrid_wind.produce import START, STOP, HOUR, period

    assert (STOP - START) // HOUR == 175320
    assert period(datetime(2024, 12, 31), 24)[-1] == STOP
    assert period(datetime(2008, 2, 29), 24)[-1] == datetime(2008, 3, 1)
    for start, n in [(STOP, 1), (START, 0), (START + HOUR / 2, 2), (START - HOUR, 1)]:
        with pytest.raises(ValueError):
            period(start, n)


def test_restart(tmp_path, monkeypatch):
    from hybrid_wind import produce

    class Grid:
        x = y = np.arange(3)
        lat = lon = np.ones((3, 3))

        def __init__(self, path):
            self.digest = produce.digest(path)

        def load(self, path, d):
            u = self.lat * d.hour
            return Wind(u, u, u, self.lat)

        def hour(self, *args, **kwargs):
            return dict(speed=self.lat, u=self.lat * 0.6, v=self.lon * 0.8, max_flux_error=1e-13)

    monkeypatch.setattr(produce, "Domain", Grid)
    base = tmp_path / "domain.nc"
    base.write_bytes(b"grid")
    times = produce.period(produce.START, 2)
    for t in times:
        (tmp_path / t.strftime("%Y%m%dT%H%M%S.nc")).write_text(t.isoformat())
    target = tmp_path / "speed.npz"
    np.savez(
        target,
        domain_sha256=produce.digest(base),
        ending_utc=np.array(times[1:], dtype="datetime64[s]"),
        speed_m_s=np.ones((2, 3, 3)),
    )
    out = tmp_path / "out"
    args = tmp_path, out, produce.START, 2, "a" * 40, "b" * 40
    with pytest.raises(ValueError):
        produce.run(*args)
    assert produce.run(*args, target) == "published"
    assert produce.run(*args, target) == "verified"
    next(out.glob("*.ready")).unlink()
    assert produce.run(*args, target) == "published"
    with pytest.raises(ValueError, match="mix"):
        produce.run(*args, diagnostic=True)
    from hybrid_wind.audit import audit

    checked = audit(out, times[0], times[-1])
    assert checked["complete"] and checked["covered"] == 2
    archive = audit(out)
    assert not archive["complete"] and archive["hours"] == 175320
    assert archive["missing"] == [["2005-01-01T02:00:00", "2025-01-01T00:00:00"]]
    import shutil

    shutil.copytree(out, out / "duplicate")
    assert audit(out)["overlaps"] == [["2005-01-01T00:00:00", "2005-01-01T02:00:00"]]
    next(out.glob("*.nc")).write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="checksum"):
        produce.run(*args, target)


def test_mlwind_footprint():
    from hybrid_wind.operational import locate

    x = np.arange(125, 1000, 250)
    for axis in [x, x[::-1]]:
        i, edge = locate(axis, np.array([-50, 125, 374, 1020]))
        np.testing.assert_array_equal(axis[i], [125, 125, 375, 875])
        np.testing.assert_array_equal(edge, [-50, 125, 374, -20])


def test_slope_following_increment():
    k, j, i = np.indices((6, 9, 7))
    z = k * 20.0 + i * 50.0
    mesh = Terrain(z, z[:-1] + 10, 250)
    a = np.ones_like(mesh.dz)
    wind = Wind(5 * a, 2 * a, a, 1.1 * a)
    out, flux = mesh.balance(wind, 3 * a[0], 0.75, increments=True, tangent=True)
    np.testing.assert_allclose(flux.z, 0, atol=1.0e-12)
    assert np.all(out.u < wind.u)
    np.testing.assert_allclose(flux.residual(), 0, atol=1.0e-12)


def test_early_metadata(tmp_path):
    from hybrid_wind.produce import quality

    path = tmp_path / "early.npz"
    args = "historical_mlwind", path, np.array([1, 2])
    for code in [0, 1, 2, 3]:
        np.savez(path, context=["STA", "STB"], lag_fill=[code, 0], context_count=[1, 2])
        if code in (1, 2):
            assert quality(*args) == dict(lag_fill=[code, 0], context_count=[1, 2])
        else:
            with pytest.raises(ValueError):
                quality(*args)


def test_compensated_column_transport():
    from hybrid_wind.column import prepare, adjust

    k, j, i = np.indices((25, 7, 11))
    z = k * (20 + k * 1.7) + i * 50 + j * 20 * np.exp(-k * 0.1)
    mesh = Terrain(z, (z[:-1] + z[1:]) / 2, 250)
    rng = np.random.default_rng(10)
    a = rng.normal(size=mesh.dz.shape)
    w = Wind(a + 3, a + 1, a * 0.2, 1 + 0.05 * a)
    base = prepare(mesh, w)
    scale = rng.uniform(-0.8, 2, (7, 11))
    scale[[0, -1]] = 0
    scale[:, [0, -1]] = 0
    out, f = adjust(mesh, base, scale)
    np.testing.assert_allclose(f.residual(), 0, atol=1e-11)
    for v, b in zip(mesh.at10(out), mesh.at10(base.wind)):
        np.testing.assert_allclose(v, b * (1 + scale), atol=1e-12)
    np.testing.assert_array_equal(f.z[[0, -1]], base.flux.z[[0, -1]])
    np.testing.assert_array_equal(f.x[:, :, [0, -1]], base.flux.x[:, :, [0, -1]])
    np.testing.assert_array_equal(f.y[:, [0, -1]], base.flux.y[:, [0, -1]])
    for name in ("x", "y"):
        np.testing.assert_allclose(
            (getattr(f, name) - getattr(base.flux, name)).sum(0), 0, atol=1e-12
        )


def test_spatial_difference_uses_site_weighting():
    from hybrid_wind.score_pair import spatial_difference

    e = np.array([0, 1, 100000.0])
    zero = np.zeros(3)
    a = spatial_difference(e, zero, zero, np.array([1.0, 1.0, 4.0]), zero)
    assert a["blocks"] == 2 and a["mae_change"] == 2
    assert a["low"] == 1 and a["high"] == 4


def test_direct_remap_matches_target_column_rules():
    from hybrid_wind.direct import interpolate
    from preprocessing.hicarprep.vertical import _interpolate_ordered_height_profile

    hhl = np.broadcast_to(np.arange(7)[:, None, None] * 100.0, (7, 2, 3))
    terrain = np.array([[-70, 0, 10], [50, 150, 299]])
    target = terrain + np.array([0, 10, 35, 95, 250])[:, None, None]
    values = np.random.default_rng(23).normal(size=hhl.shape)
    for wind in (True, False):
        v = values[:-1] if wind else values
        out = interpolate(hhl, v, target, wind)
        for j, i in np.ndindex(2, 3):
            z = hhl[:, j, i]
            if wind:
                z = (z[1:] + z[:-1]) / 2
            offset = (
                np.searchsorted(z, terrain[j, i], side="right") if wind and terrain[j, i] > 1 else 0
            )
            bound = 0.02 if wind else 0.0
            ref = _interpolate_ordered_height_profile(
                z[offset:],
                v[offset:, j, i],
                target[int(wind) :, j, i],
                lower_gradient_bounds=(-bound, bound),
            )
            np.testing.assert_allclose(out[:, j, i], ref, atol=1e-13)


def test_native_lattice_and_support():
    from hybrid_wind.lv95 import lattice, taper

    s = dict(x=np.arange(2474125, 2844000, 250), y=np.arange(1059125, 1324000, 250))
    x, y, cut = lattice(s, "cha")
    assert (x[64], y[64]) == (2570875, 1220125)
    np.testing.assert_array_equal(s["x"][cut[1]], x)
    np.testing.assert_array_equal(s["y"][cut[0]], y)
    f = taper(x, y, 8000)
    assert f.shape == (129, 129)
    assert f[64, 64] == 1 and f[:, 0].max() == f[-1].max() == 0
    assert f[16, 64] == pytest.approx(0.5)
    with pytest.raises(ValueError):
        taper(x, y, 20000)
    with pytest.raises(AssertionError):
        lattice(dict(s, x=s["x"] + 1), "swiss")
    with pytest.raises(AssertionError):
        lattice(dict(s, y=s["y"][::-1]), "cha")


def test_direct_midnight_provenance(tmp_path, monkeypatch):
    from datetime import datetime
    from hybrid_wind import block

    dom = object.__new__(block.DirectDomain)
    dom.provenance = dict(hhl="fixed", donors="mask", source="icon", target="swiss", weights="rbf")
    dom.geom = dom.op = dom.hhl = dom.hfl = dom.backend = None
    when = datetime(2020, 1, 14)
    path = tmp_path / "endpoint.npz"
    np.savez(path, valid=when.isoformat(), **dom.provenance)
    monkeypatch.setattr(block, "remap_wind", lambda *a, **kw: Wind(0, 0, np.array([0]), 1))
    assert dom.load(path, when).w[0] == 0
    with pytest.raises(ValueError, match="endpoint"):
        dom.load(path, datetime(2020, 1, 13, 23))
    dom.provenance["hhl"] = "changed"
    with pytest.raises(ValueError, match="endpoint"):
        dom.load(path, when)


def test_withheld_grid_identity_and_time(tmp_path):
    from hybrid_wind.holdout_target import build
    from hybrid_wind.produce import digest, quality, withheld_hash
    from datetime import datetime
    import netCDF4 as nc

    domain, ml, target = [tmp_path / k for k in ("domain.nc", "gp.npz", "target.npz")]
    x = np.array([2474125, 2474375])
    y = np.array([1059125, 1059375])
    with nc.Dataset(domain, "w") as f:
        f.epsg = 2056
        for k, a in [("x", x), ("y", y)]:
            f.createDimension(k, 2)
            f.createVariable(k, "f8", k)[:] = a
        f.createVariable("support", "f4", ("y", "x"))[:] = 1
    args = dict(
        x=x,
        y=y,
        context=np.arange(685),
        excluded=np.arange(685, 768),
        hour=986,
        context_count=490,
        speed=np.ones((2, 2)),
    )
    np.savez(ml, **args)
    with pytest.raises(ValueError, match="interval"):
        build(domain, ml, datetime(2020, 2, 11, 0), target)
    start = datetime(2020, 2, 11, 1)
    build(domain, ml, start, target)
    assert withheld_hash(target) == digest(ml)
    assert quality("withheld_mlwind", target, np.array([88634]))["context_count"] == [490]
    np.savez(ml, **dict(args, excluded=np.arange(83)))
    with pytest.raises(ValueError, match="exclusion"):
        build(domain, ml, start, target)
    np.savez(ml, **dict(args, x=x + 1))
    with pytest.raises(AssertionError):
        build(domain, ml, start, target)


def test_neutral_profile_keeps_valleys_and_free_air():
    from hybrid_wind.shear import profile

    z = np.broadcast_to(np.array([10, 100, 1500])[:, None, None], (3, 2, 2))
    rise = np.array([[-100, 0], [90, 90]])
    roughness = np.array([[0.1, 0.1], [0.1, 1]])
    factor = profile(z, rise, roughness)
    np.testing.assert_array_equal(factor[:, 0], 1)
    assert factor[0, 1, 0] == pytest.approx(np.log(101) / np.log(1001))
    assert 0 < factor[0, 1, 1] < factor[0, 1, 0] < factor[1, 1, 0] < 1
    np.testing.assert_allclose(factor[-1], 1, atol=1e-7)
    with pytest.raises(ValueError):
        profile(z, rise, roughness * 0)


def test_direction_wrap_and_quality():
    import pandas as pd
    from hybrid_wind.score_directions import observed, angle_error

    t = pd.date_range("2020-02-11 01:10", periods=6, freq="10min")
    samples = pd.DataFrame(dict(time=t, meas_site=1, dq=4, fkl010z0=10, dkl010z0=[359, 1] * 3))
    samples["dq.1"] = 4
    np.testing.assert_allclose(
        observed(samples, t[-1]), [10, 0, -10 * np.cos(np.deg2rad(1))], atol=1e-10
    )
    assert angle_error(1, 0, 0, 2) == pytest.approx(90)
    assert angle_error(1, 0, -2, 0) == pytest.approx(180)
    with pytest.raises(ValueError):
        angle_error(0, 0, 1, 1)
    with pytest.raises(ValueError):
        observed(samples.iloc[1:], t[-1])
    samples.loc[3, "dq.1"] = 3
    with pytest.raises(ValueError):
        observed(samples, t[-1])


def test_holdout_margin_removes_neighbouring_hours():
    from hybrid_wind.reserve import split_masks

    strict, margin = split_masks(np.arange(1, 7), np.array([0, 5]))
    np.testing.assert_array_equal(strict, [1, 1, 1, 1, 0, 1])
    np.testing.assert_array_equal(margin, [0, 1, 1, 0, 0, 0])


def test_directional_exposure_uses_parent_wind_and_child_terrain():
    from hybrid_wind.exposure import select
    from hybrid_wind.first_day import sector

    u = np.array([[1, -1], [0, 0]])
    v = np.array([[0, 0], [1, -1]])
    az = sector(dict(NWP_U_10M=u, NWP_V_10M=v))
    np.testing.assert_array_equal(az, [[54, 18], [36, 0]])
    t = np.arange(72 * 8 * 8).reshape(72, 8, 8)
    expected = 64 * az.repeat(4, 0).repeat(4, 1) + np.arange(64).reshape(8, 8)
    np.testing.assert_array_equal(select(t, az), expected)
    with pytest.raises(ValueError):
        select(t[:, :7], az)


def test_reconstructed_speed_lags(tmp_path):
    from hybrid_wind.hindcast import predictors

    path = tmp_path / "raw.npz"
    fields = {}
    for suffix in ("10M", "10M_AV", "ml71", "ml80", "pl700", "pl850"):
        fields["NWP_U_" + suffix] = np.array([3, 6, 9])[:, None]
        fields["NWP_V_" + suffix] = np.array([4, 8, 12])[:, None]
    np.savez(path, **fields)
    with np.load(path) as raw:
        for h in (1, 2):
            f = predictors(raw, h)
            assert f["NWP_WSPEED_p1h_10M_AV"].item() == 5
            assert f["NWP_WSPEED_10M_AV"].item() == 5 * h
            assert f["NWP_WSPEED_m1h_10M_AV"].item() == 5 * (h + 1)
        with pytest.raises(ValueError):
            predictors(raw, 3)


def test_early_mask_excludes_move_days_nonpositive_and_distant_masts():
    import pandas as pd
    from hybrid_wind.early_network import masks

    t = pd.date_range("2005-01-01", periods=5, freq="D")
    obs = pd.DataFrame(dict(A=[1, 2, 0, 1, 1], B=[1] * 5), index=t)
    xy = pd.DataFrame(dict(x=[0, 0], y=[0, 0]), index=["A", "B"])
    df = pd.DataFrame(
        dict(
            nat_abbr=["A", "B"],
            smn=True,
            height_ag=10,
            e_coord=[49, 50],
            n_coord=0,
            since_date="2005-01-01",
            till_date="2005-01-05",
        )
    )
    active = masks(t, obs, df, xy)
    np.testing.assert_array_equal(active[:, 0], [False, True, False, True, False])
    assert not active[:, 1].any()
    with pytest.raises(ValueError, match="overlapping"):
        masks(t, obs, pd.concat([df, df]), xy)


def test_transition_seasonal_hours():
    from hybrid_wind.transition import indices

    rows = indices(True)
    np.testing.assert_array_equal(rows[:168], indices(False))
    times = np.datetime64("2010-01-01T00") + rows.astype("timedelta64[h]")
    assert len(np.unique(times)) == 672
    np.testing.assert_array_equal(
        times[::168],
        np.array(["2010-01-01", "2010-04-01", "2010-07-01", "2010-10-01"], dtype="datetime64[h]"),
    )


def test_cycles_have_exact_hourly_halos():
    from datetime import datetime, timedelta
    from hybrid_wind.cycle import schedule

    day = datetime(2020, 2, 11)
    plan = schedule(day, 24)
    assert plan[day - timedelta(days=1)] == [list(range(1390, 1441, 10)), []]
    assert plan[day] == [list(range(10, 1441, 10)), list(range(60, 1440, 60))]
    assert plan[day + timedelta(days=1)] == [list(range(10, 61, 10)), [0]]
    assert schedule(datetime(2005, 1, 1), 2) == {
        datetime(2005, 1, 1): [list(range(10, 181, 10)), [60, 120]]
    }
    with pytest.raises(ValueError):
        schedule(day, 25)


def test_portable_missing_station_isolation():
    from hybrid_wind.portable import Frozen

    gp = Frozen.__new__(Frozen)
    gp.p = {"noise": 1.0}
    gp.variance = 0.5
    gp.a, gp.b, gp.c = 4.4, 0.72, 0.054
    gp.q, gp.w = np.polynomial.hermite.hermgauss(40)
    gp.w /= np.sqrt(np.pi)
    gp.encode = lambda x: (x[:, 0], x[:, 1:])
    x = np.array([[0.2, 0.0], [0.3, 0.1]])
    y = np.array([5.0, np.nan])
    obs = gp.predict(gp.condition(x, y, "observed"), x)
    ref = gp.predict(gp.condition(x[:1], y[:1], "replay"), x)
    np.testing.assert_allclose(obs, ref)
    full = gp.predict(gp.condition(x, y, "replay"), x)
    np.testing.assert_allclose(obs[1], full[1])
    assert np.all(full[2] < obs[2])
    with pytest.raises(ValueError):
        gp.condition(x, y * np.nan)


def test_interval_score_penalises_misses_in_both_tails():
    from hybrid_wind.interval_transfer import evaluate

    x = np.array([0.0, 1.0, 3.0, 4.0])
    low = np.ones(4)
    high = low + 2
    assert evaluate(x, low, high) == dict(
        count=4, coverage=0.5, width=2.0, score=12.0, low=1, high=1
    )
    with pytest.raises(ValueError):
        evaluate(x, high, low)


def test_gp_checkpoint_publication_and_identity(tmp_path):
    from hybrid_wind.checkpoint import checkpoint, store, restore

    t = np.datetime64("2005-01-01T01:00:00")
    speed = np.ones((4, 6), dtype="f4")
    inputs = ["source", "weather", "station", "terrain"]

    def load():
        return restore(tmp_path, t, inputs, speed.shape)

    assert load() is None
    store(tmp_path, t, inputs, speed)
    np.testing.assert_array_equal(load(), speed)
    with pytest.raises(ValueError, match="identity"):
        restore(tmp_path, t, inputs + ["change"], speed.shape)
    with pytest.raises(ValueError, match="invalid"):
        restore(tmp_path, t, inputs, (6, 4))
    with pytest.raises(FileExistsError):
        store(tmp_path, t, inputs, speed)
    path = checkpoint(tmp_path, t)
    path.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="checksum"):
        load()
    path.with_suffix(".npz.ready").unlink()
    assert load() is None


def test_day_join_checks_both_adjacent_wind_predictors():
    from hybrid_wind.daily import verify_halo

    a = dict(
        ending_utc=np.array(["2005-01-02T00"], dtype="datetime64[s]"),
        ids=["A"],
        NWP_WSPEED_10M_AV=np.array([[1.0, 2.0]]),
        NWP_WSPEED_m1h_10M_AV=np.array([[3.0, 4.0]]),
    )
    b = dict(
        ending_utc=a["ending_utc"] + np.timedelta64(1, "h"),
        ids=["A"],
        NWP_WSPEED_10M_AV=np.array([[3.0, 4.0]]),
        NWP_WSPEED_p1h_10M_AV=np.array([[1.0, 2.0]]),
    )
    verify_halo(a, b)
    for k in ("NWP_WSPEED_10M_AV", "NWP_WSPEED_p1h_10M_AV"):
        with pytest.raises(AssertionError):
            verify_halo(a, {**b, k: b[k] + 0.01})


def test_match_network_hours_excludes_interval_start_leap_day():
    from hybrid_wind.network_replay import matching_hours

    t = np.arange(
        np.datetime64("2005-01-01T01"), np.datetime64("2025-01-01T01"), np.timedelta64(1, "h")
    )
    first, second = matching_hours(t)
    assert t[first[-1]] == np.datetime64("2006-01-01T00")
    assert t[second[-1]] == np.datetime64("2021-01-01T00")
    assert t[second[59 * 24 - 1]] == np.datetime64("2020-02-29T00")
    assert t[second[59 * 24]] == np.datetime64("2020-03-01T01")


def test_missing_direction_preserves_only_complete_scalar():
    import pandas as pd
    from hybrid_wind.opening import sample

    t = pd.date_range("2005-01-01 00:10", periods=6, freq="10min")
    samples = pd.DataFrame(
        dict(time=t, meas_site=1, dq=4, fkl010z0=0.1, dkl010z0=[np.nan] + [100] * 5)
    )
    samples["dq.1"] = 4
    np.testing.assert_allclose(sample(samples, t[-1]), [0.1, np.nan, np.nan])
    with pytest.raises(ValueError):
        sample(samples.iloc[:-1], t[-1])


def test_national_sampling_uses_cell_and_parent():
    from hybrid_wind.daily_product import indices

    p = dict(
        x=np.arange(2474125, 2844000, 250), y=np.arange(1059125, 1324000, 250), context=["train"]
    )
    c = dict(
        excluded=["test"],
        ids=["test"],
        e=np.array([[2474999], [2475001]]),
        n=np.array([[1059999], [1060001]]),
    )
    j, i = indices(p, c)
    for axis in (j, i):
        np.testing.assert_array_equal(axis, [[3], [4]])
        np.testing.assert_array_equal(axis // 4, [[0], [1]])
    with pytest.raises(ValueError, match="split"):
        indices(dict(p, context=["test"]), c)
    with pytest.raises(ValueError, match="off grid"):
        indices(p, dict(c, e=c["e"] - 10000))


def test_calendar_resampling():
    from hybrid_wind.network_error import scores, weights

    days = weights(12)
    np.testing.assert_array_equal(days.sum(1), 366)
    y = np.full((8784, 2), 10.0)
    y[59 * 24 : 60 * 24] = np.nan
    result = scores(y + [2, -4], y, days, {"all": np.array([True, True])})
    for key in ["all", "annual"]:
        np.testing.assert_array_equal(result[key], 3)
    np.testing.assert_array_equal(result["CSI"], 0.5)


def test_private_month_boundary_and_restart(tmp_path):
    from hybrid_wind.calendar_plan import months, monthly, publish

    entries = list(months())
    assert len(entries) == 240 and entries[-1][1].stop == 175320
    assert sum((sl.stop - sl.start) == 696 for _, sl in entries) == 5
    data = {
        "ids": np.array(["a"]),
        "y": np.arange(175320)[:, None],
        "ending_utc": np.arange(175320) + 1,
    }
    first = monthly(data, entries[0][1])
    two = np.asfortranarray(np.ones((744 * 2, 2)))
    assert monthly(dict(data, y=two), entries[0][1])["y"].flags.f_contiguous
    assert first["ending_utc"][-1] == 744 and monthly(data, entries[1][1])["ending_utc"][0] == 745
    path = tmp_path / "month.npz"
    assert publish(path, first)
    assert not publish(path, first)
    with pytest.raises(AssertionError):
        publish(path, dict(first, y=first["y"] + 1))


def test_vector_control_keeps_direction():
    from hybrid_wind.vector_control import controls

    m = controls(np.array([1.0]), np.array([-3.0]), np.array([4.0]))
    np.testing.assert_allclose(m["blend"], [[-1.2], [1.6]])
    with pytest.raises(ValueError):
        controls(1.0, 0.0, 0.0)


def test_daily_skill_uses_equal_sites_and_matched_events():
    from hybrid_wind.dense_score import speed_metrics

    obs = np.array([[10.0, 8.0], [np.nan, 5.0]])
    pred = np.array([[9.0, 10.0], [20.0, 9.0]])
    s = speed_metrics(obs, pred)
    assert (s["mae"], s["bias"], s["mean_error"]) == (2.0, 1.0, 2.0)
    assert (s["n"], s["hits"], s["miss"], s["false"]) == (3, 1, 0, 2)
    with pytest.raises(ValueError):
        speed_metrics(obs, pred * np.nan)


def test_archive_retry_and_conflict(tmp_path):
    from hybrid_wind.publish import transfer
    from hybrid_wind.produce import digest

    src = tmp_path / "block.nc"
    src.write_bytes(b"valid")
    dest = tmp_path / "products"
    meta = dict(sha256=digest(src), origin=1)
    assert transfer(src, dest, meta)
    assert not transfer(src, dest, meta)
    assert (dest / "block.nc.ready").read_text().strip() == digest(src)
    with pytest.raises(ValueError):
        transfer(src, dest, dict(meta, origin=2))
    (dest / "block.nc").write_bytes(b"changed")
    with pytest.raises(ValueError):
        transfer(src, dest, meta)
    assert (dest / "block.nc").read_bytes() == b"changed"


def test_archive_recovery_and_interrupted_transfer(tmp_path):
    from hybrid_wind.publish import transfer
    from hybrid_wind.produce import digest

    src = tmp_path / "block.nc"
    src.write_bytes(b"valid")
    dest = tmp_path / "products"
    with pytest.raises(ValueError):
        transfer(src, dest, dict(sha256="0" * 64))
    assert not (dest / "block.nc.ready").exists()
    (dest / "block.nc").write_bytes(src.read_bytes())
    assert not transfer(src, dest, dict(sha256=digest(src)))
    assert (dest / "block.nc.ready").is_file()


def test_heldout_values_cannot_change_training_factor():
    from hybrid_wind.crossday import factor

    valid = np.array([True, False])
    scale = np.ones((2, 2))
    e = np.array([[2.0, 5.0], [3.0, 10.0]])
    assert factor(e, scale, valid) == 3.0
    e[:, 1] = 1.0e6
    assert factor(e, scale, valid) == 3.0
    with pytest.raises(ValueError):
        factor(e, scale * 0, valid)


def test_weather_calibration_excludes_full_days_by_start():
    from hybrid_wind.weather_intervals import keep_days

    ends = np.array(
        ["2020-02-04T00", "2020-02-04T01", "2020-02-19T00", "2020-02-19T01"], dtype="datetime64[h]"
    )
    np.testing.assert_array_equal(keep_days(ends), [True, False, False, True])


def test_resume_calendar_rejects_swapped_packages(tmp_path):
    from hybrid_wind.reconcile import calendar
    from hybrid_wind.produce import START, HOUR, digest
    import json

    path = tmp_path / "days.jsonl"
    rows = []
    for i in range(7305):
        t = START + 24 * i * HOUR
        rows.append(
            dict(
                begin=t.isoformat(timespec="hours"),
                intervals=24,
                mask_sha="0" * 64,
                stations=t.strftime("%Y-%m.npz"),
                stations_sha="1" * 64,
                min_reports=2,
                max_reports=15,
            )
        )

    def write():
        path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        path.with_suffix(".jsonl.ready").write_text(digest(path))

    write()
    assert len(calendar(path)) == 7305
    rows[1]["stations_sha"] = "2" * 64
    write()
    with pytest.raises(ValueError, match="invalid daily"):
        calendar(path)


def test_vector_attribution():
    from hybrid_wind.vector_effect import decompose

    np.testing.assert_allclose(decompose(1.0, 0.0, 3.0, 0.0, 1.0, 0.0), [-2, 0])
    np.testing.assert_allclose(decompose(1.0, 0.0, -1.0, 0.0, 1.0, 0.0), [0, -2])
    with pytest.raises(ValueError):
        decompose(1.0, 0.0, 0.0, 0.0, 1.0, 0.0)


def test_current_hour_factor_uses_no_future_or_target():
    from hybrid_wind.crossday import hourly_factor

    e = np.array([[1.0, 10.0], [2.0, 30.0]])
    scale = np.ones_like(e)
    active = np.array([True, False])
    np.testing.assert_array_equal(hourly_factor(e, scale, active), [[1.0], [2.0]])
    e[1, 0] = np.nan
    with pytest.raises(ValueError):
        hourly_factor(e, scale, active)


@pytest.mark.parametrize("boundary", ["fixed_sides", "open_sides", "uniform_top", "resistive_top"])
def test_projection_matches_independent_minimum_norm(boundary):
    # Assemble the divergence of every permitted face change independently.
    shape = (3, 3, 4)
    rng = np.random.default_rng(439)
    dz = rng.uniform(5, 30, shape)
    dx = 12.0
    f = Flux(rng.normal(size=(3, 3, 5)), rng.normal(size=(3, 4, 4)), rng.normal(size=(4, 3, 4)))
    f.z[0] = 0
    thick = dz.mean(axis=(1, 2))
    a = thick / dx**2
    b = np.r_[0, 2 / (thick[1:] + thick[:-1]), 2 / thick[-1]]
    if boundary == "resistive_top":
        b[-1] = 2 / (thick[-1] + 4000)
    columns = []

    def add(axis, ix, weight):
        change = Flux(*(np.zeros_like(v) for v in (f.x, f.y, f.z)))
        getattr(change, axis)[ix] = np.sqrt(weight)
        columns.append(change)

    for k, j, i in np.ndindex(shape):
        if i:
            add("x", (k, j, i), a[k])
        if j:
            add("y", (k, j, i), a[k])
        if k:
            add("z", (k, j, i), b[k])
        elif boundary != "uniform_top":
            add("z", (-1, j, i), b[-1])
        if boundary == "open_sides":
            if i == 0:
                for side in (0, -1):
                    add("x", (k, j, side), 2 * a[k])
            if j == 0:
                for side in (0, -1):
                    add("y", (k, side, i), 2 * a[k])
    if boundary == "uniform_top":
        add("z", -1, b[-1] / (shape[1] * shape[2]))
    matrix = np.column_stack([c.residual().ravel() for c in columns])
    weights = np.linalg.lstsq(matrix, -f.residual().ravel(), rcond=None)[0]
    actual = project(f, dz, dx, boundary=boundary)
    for axis in "xyz":
        expected = getattr(f, axis) + sum(w * getattr(c, axis) for w, c in zip(weights, columns))
        np.testing.assert_allclose(getattr(actual, axis), expected, atol=2e-12, rtol=0)
    np.testing.assert_allclose(actual.residual(), 0, atol=2e-12)


def test_physical_face_length_and_unit_metric():
    k, j, i = np.indices((5, 6, 7))
    z = k * 25.0 + 3 * i + 2 * j
    levels = (z[1:] + z[:-1]) / 2
    mesh = Terrain(z, levels, 250)
    r = 1.002
    rng = np.random.default_rng(6)
    wind = Wind(*(rng.normal(size=levels.shape) for _ in range(3)), np.ones_like(levels))
    result, flux = mesh.balance(wind, increments=True, length_factor=np.full((6, 7), r))
    np.testing.assert_allclose(flux.residual(), 0, atol=1e-12)
    standard, base = mesh.balance(wind, increments=True)
    unity, one = mesh.balance(wind, increments=True, length_factor=np.ones((6, 7)))
    for a in "uvw":
        np.testing.assert_array_equal(getattr(standard, a), getattr(unity, a))
    np.testing.assert_allclose(flux.x[:, :, [0, -1]], r * base.x[:, :, [0, -1]])
    np.testing.assert_allclose(one.z, base.z)
    assert np.isfinite(result.w).all()
    with pytest.raises(ValueError):
        mesh.balance(wind, length_factor=np.zeros((6, 7)))


def test_loo_matches_literal_station_deletion():
    from hybrid_wind.portable import Frozen
    from hybrid_wind.cell_intervals import calibrate

    gp = Frozen.__new__(Frozen)
    gp.p = {"noise": 0.7}
    gp.variance = 0.8
    gp.a, gp.b, gp.c = 4.4, 0.72, 0.054
    gp.q, gp.w = np.polynomial.hermite.hermgauss(40)
    gp.w /= np.sqrt(np.pi)
    gp.encode = lambda x: (x[:, 0], x[:, 1:])
    x = np.random.default_rng(134).normal(size=(12, 5))
    y = np.array([0.0, np.nan, 5.0, 3.0, 9.0, 2.0, 10.0, 4.0, 8.0, 7.0, 6.0, 1.0])
    x[1] = np.nan
    direct = []
    for i in np.flatnonzero(np.isfinite(y)):
        obs = y.copy()
        obs[i] = np.nan
        direct.append(gp.predict(gp.condition(x, obs, "observed"), x[i : i + 1]))
    np.testing.assert_allclose(
        gp.leave_one_out(x, y), np.concatenate(direct, axis=1), atol=1e-10, rtol=0
    )
    result = calibrate(gp, x[None], y[None])
    assert result["loo_count"] == [11] and result["loo_factor"][0] > 0
    with pytest.raises(ValueError):
        calibrate(gp, x[None, :10], y[None, :10])


def test_year_and_month_completeness_use_interval_start():
    from hybrid_wind.verification_plan import annual_sets

    t = np.arange(
        np.datetime64("2020-01-01T01"), np.datetime64("2021-01-01T01"), np.timedelta64(1, "h")
    )
    valid = np.ones((len(t), 3), bool)
    valid[: 31 * 24, 0] = False
    valid[::4, 1] = False
    annual, balanced, fraction = annual_sets(t, valid)
    np.testing.assert_array_equal(annual, [True, False, True])
    np.testing.assert_array_equal(balanced, [False, False, True])
    assert fraction[0, 0] == 0 and fraction[-1, 0] == 1
    with pytest.raises(ValueError):
        annual_sets(t[:1000], valid[:1000])


def test_level_normal_adjustment_preserves_cross_level_flow():
    from hybrid_wind.vertical_audit import normal_adjustment

    k, j, i = np.indices((4, 5, 6))
    z = 50 * k + 2 * i - 3 * j
    u, v, w0, dw = np.random.default_rng(710).normal(size=(4, *z.shape))
    state = Wind(u, v, w0 + dw, np.ones_like(u))
    out = normal_adjustment(state, w0, z, 2.0)
    np.testing.assert_allclose(
        out.w - out.u + 1.5 * out.v, state.w - state.u + 1.5 * state.v, atol=1e-13
    )
    np.testing.assert_allclose(1.5 * out.u + out.v, 1.5 * u + v, atol=1e-13)
    norm2 = (out.u - u) ** 2 + (out.v - v) ** 2 + (out.w - w0) ** 2
    np.testing.assert_allclose(norm2, dw**2 / 4.25, atol=1e-13)
    flat = normal_adjustment(state, w0, 50 * k, 2.0)
    for key in "uvw":
        np.testing.assert_allclose(getattr(flat, key), getattr(state, key), atol=1e-13)


def test_normal_scores_use_complete_vectors_and_scalar_threshold():
    from hybrid_wind.sensitivity_score import compare_normal

    a = dict(
        obs=np.array([[1.0, 3.0, 5.0]]),
        measured=np.array([[[1.0, 1.0, 0.0], [3.0, 2.0, 0.0], [5.0, np.nan, np.nan]]]),
        tpi=np.array([-60, 0, 70]),
        e=np.arange(3) * 80000,
        n=np.arange(3),
    )
    control = np.array([[1.0, 1.0, 1.0], [1.0, 1.0, 1.0], [0.0, 0.0, 0.0]])
    alt = np.array([[1.0, 3.0, 5.0], [1.0, 0.0, 1.0], [0.0, 2.0, 0.0]])
    scores = compare_normal(a, 0, control, alt).set_index("group")
    assert scores.loc["all", "normal"] == 0
    assert scores.loc["vector", "n"] == 2
    assert scores.loc["direction", "n"] == 1
    assert scores.loc["direction", "normal"] == 90


def test_terrain_day_chunks_share_one_endpoint_and_cover_every_hour():
    from hybrid_wind.terrain_day import segments

    for hours, workers in ((2, 2), (24, 6)):
        parts = segments(hours, workers)
        assert len(parts) == workers
        assert [i for start, stop in parts for i in range(start, stop)] == list(range(hours))
        assert all(left[1] == right[0] for left, right in zip(parts, parts[1:]))
    for hours, workers in ((24, 5), (24, 0), (2, 3), (48, 6)):
        with pytest.raises(ValueError):
            segments(hours, workers)


def test_terrain_comparison_keeps_station_hours_together():
    from hybrid_wind.terrain_score import compare

    valid = np.array([[True, True], [True, False], [True, False]])
    change = np.array([[0.0, 4.0], [0.0, np.nan], [0.0, np.nan]])
    args = (np.array([0, 60000]), np.zeros(2), valid, np.zeros_like(change), change)
    equal = compare(*args)
    pooled = compare(*args, pooled=True)
    assert equal["normal"] == 2 and pooled["normal"] == 1
    assert pooled["n"] == 4 and pooled["sites"] == 2 and pooled["blocks"] == 2
    assert pooled["low"] == 0 and pooled["high"] == 4
    with pytest.raises(ValueError):
        compare(*args[:2], ~valid, *args[3:])


@pytest.mark.parametrize(
    "dims", [("time", "station"), ("station", "time"), ("station",), ("time",)]
)
def test_parent_station_read_matches_across_time_chunks(tmp_path, dims):
    import json
    from hybrid_wind.holdout import station_values

    shape = {"time": 6, "station": 4}
    sizes = {"time": 3, "station": 4}
    meta = {
        "shape": [shape[k] for k in dims],
        "dimension_names": list(dims),
        "chunk_grid": {"configuration": {"chunk_shape": [sizes[k] for k in dims]}},
        "data_type": "float32",
    }
    (tmp_path / "var").mkdir()
    (tmp_path / "var" / "zarr.json").write_text(json.dumps(meta))
    array = np.arange(np.prod(meta["shape"])).reshape(meta["shape"])

    def read(folder, key, *index):
        if "time" not in dims:
            return array
        d = dims.index("time")
        return np.split(array, 2, axis=d)[index[d]]

    rows = np.array([2, 3, 5])
    cols = np.array([3, 1])
    actual = station_values(tmp_path, "var", read, rows, cols)
    expected = np.empty((3, 2))
    for i, t in enumerate(rows):
        for j, s in enumerate(cols):
            expected[i, j] = array[tuple(t if name == "time" else s for name in dims)]
    np.testing.assert_array_equal(actual, expected)


def test_holdout_mask_rejects_training_margin_and_missing_reports():
    from hybrid_wind.holdout_score import match

    plan = dict(
        ids=np.array(["a", "b"]),
        ending_utc=np.arange(4),
        margin=np.array([True, True, True, False]),
        good=np.array([[True, False]] * 4),
    )
    s = dict(ids=plan["ids"], ending_utc=np.arange(2), obs=np.ones((2, 2)))
    np.testing.assert_array_equal(match(plan, s), plan["good"][:2])
    with pytest.raises(ValueError):
        match(plan, dict(s, ending_utc=np.array([2, 3])))
    with pytest.raises(ValueError):
        match(plan, dict(s, ending_utc=np.array([0, 2])))
    with pytest.raises(ValueError):
        match(plan, dict(s, obs=np.full((2, 2), np.nan)))


def test_daily_overlap_compares_each_predictor_and_timestamp():
    from hybrid_wind.prefix_check import initial

    t = np.arange(1, 25).astype("datetime64[h]")
    w = dict(ids=np.array(["x"]), weights="abc")
    a = dict(**w, ending_utc=t[:2], lag_fill=np.zeros(2), NWP_W=np.array([3, 5]))
    b = dict(**w, ending_utc=t, lag_fill=np.zeros(24), NWP_W=np.arange(3, 51, 2))
    assert initial(a, b, t) == 2
    with pytest.raises(AssertionError):
        initial(dict(a, NWP_W=np.array([3, 6])), b, t)
    with pytest.raises(AssertionError):
        initial(dict(a, ending_utc=t[1:3]), b, t)


def test_january_archive_spinup_and_scored_day_are_separate():
    from datetime import datetime
    from hybrid_wind.dense import hicar_segments

    assert hicar_segments(datetime(2019, 12, 30)) == ("2020-01", 0, True)
    assert hicar_segments(datetime(2019, 12, 31)) == ("2020-01", 2, True)
    with pytest.raises(ValueError):
        hicar_segments(datetime(2019, 12, 29))
    assert hicar_segments(datetime(2020, 1, 1)) == ("2020-01", 4, False)
    assert hicar_segments(datetime(2020, 2, 11)) == ("2020-02", 24, False)
    with pytest.raises(ValueError):
        hicar_segments(datetime(2019, 1, 1))
    with pytest.raises(ValueError):
        hicar_segments(datetime(2019, 12, 31, 1))


def test_worker_endpoints_and_order(monkeypatch):
    from hybrid_wind import produce
    from concurrent.futures import ThreadPoolExecutor

    dates = produce.period(produce.START, 6)
    paths = list(range(7))
    target = np.arange(6) + 10
    monkeypatch.setattr(
        produce,
        "ProcessPoolExecutor",
        lambda max_workers, mp_context: ThreadPoolExecutor(max_workers),
    )

    def worker(files, times, values, support):
        assert times == [dates[i] for i in files] and len(times) == 3
        assert files == [values[0] - 10, values[1] - 10, values[1] - 9]
        return list(zip(times[1:], values))

    monkeypatch.setattr(produce, "direct_chunk", worker)
    args = None, paths, dates, target, None, 3
    assert list(produce.hourly_fields(*args)) == list(zip(dates[1:], target))
    monkeypatch.setattr(produce, "direct_chunk", lambda *args: worker(*args)[::-1])
    with pytest.raises(ValueError, match="analysis hour"):
        list(produce.hourly_fields(*args))


def test_paired_bootstrap_preserves_sites_and_recomputes_mean_wind():
    from hybrid_wind.annual import paired_changes, sampling_weights

    e = np.array([100, 120, 60000])
    n = np.zeros(3)
    s, t, k = sampling_weights(e, n, 15, 200, 1)
    assert k == 2 and (s[:, 0] == s[:, 1]).all() and ((s[:, 0] + s[:, 2]) == 2).all()
    assert (t.sum(1) == 15).all()
    y = np.ones((15 * 24, 3)) * 3
    y[::2, 1] = np.nan
    pred = np.full_like(y, 3.0)
    pred[::2, 0] += 2
    pred[1::2, 0] -= 2
    pred[:, 1] += 1
    control = np.full_like(y, 3.0)
    out = paired_changes(y, pred, control, e, n, draws=200)
    np.testing.assert_allclose(out.change, [1, 1 / 3])
    np.testing.assert_allclose(out.low, [0, 0])
    np.testing.assert_allclose(out.high, [1.5, 0.5])
    pred[1, 0] = np.nan
    with pytest.raises(ValueError, match="incomplete"):
        paired_changes(y, pred, control, e, n, draws=20)


def test_annual_shape_and_duplicates():
    from hybrid_wind.annual import join, METHODS

    ends = np.arange("2019-12-30T01", "2020-01-01T01", dtype="datetime64[h]")
    good = np.ones((48, 3), bool)
    shared = dict(
        ids=np.arange(3),
        excluded=np.arange(4),
        e=np.arange(3),
        n=np.arange(3),
        tpi=np.zeros(3),
        ground=np.ones(3),
        ground_all=np.ones(3),
        smn=np.ones(3),
        model_sha="a",
        plan_sha="b",
        source="c",
    )
    speed = np.ones((24, 3))
    static = dict(
        shared,
        **{
            k: speed
            for k in (*METHODS, "obs", "rea_u", "rea_v", "hybrid_u", "hybrid_v", "upper", "lower")
        },
        loo_factor=np.ones(24),
        measured=np.ones((24, 3, 3)),
    )
    a, b = [dict(static, ending_utc=ends[i : i + 24]) for i in (0, 24)]
    out = join([a, b], ends, good)
    assert out["measured"].shape == (48, 3, 3)
    with pytest.raises(ValueError, match="missing"):
        join([a], ends, good)
    for broken in [a, dict(b, ids=np.arange(3)[::-1]), dict(b, obs=speed * np.nan)]:
        with pytest.raises(AssertionError):
            join([a, broken], ends, good)
    with pytest.raises(ValueError, match="invalid daily"):
        join([a, dict(b, hybrid=speed * np.nan)], ends, good)


def test_rea_catalogue_counts_and_edges():
    from datetime import datetime
    from hybrid_wind.catalogue import groups, cycles
    from hybrid_wind.predictors import categories

    params = {
        k: i for i, k in enumerate(sorted({x for *_, names in categories([], []) for x in names}))
    }
    for start, expected in [
        (datetime(2020, 2, 11), 7075),
        (datetime(2005, 1, 1), 7063),
        (datetime(2024, 12, 31), 7075),
    ]:
        result = cycles(start, 1)
        assert (
            sum(
                len(ids) * max(1, len(lev)) * len(steps)
                for _, times in result
                for _, _, lev, steps, ids in groups(times, params)
            )
            == expected
        )
        assert result[-1][1] == [set(range(10, 61, 10)), {0}, {0}]
    first = cycles(datetime(2019, 12, 31), 2)
    assert first[2][0] == datetime(2020, 1, 1)
    assert list(map(len, first[2][1])) == [144, 24, 24]
    with pytest.raises(ValueError):
        cycles(datetime(2020, 2, 11), 32)


def test_rea_catalogue_gap_and_duplicate():
    from datetime import datetime
    from hybrid_wind.catalogue import inventory, minutes

    assert [minutes(k) for k in ["24", "10m", "1h10m"]] == [1440, 10, 70]

    class Store:
        def list(self, req, keys):
            assert keys and req["step"] == ["10m", "1", "70m"]
            for s in self.steps:
                yield {"keys": dict(req, step=s, param="503743"), "length": 1000}

    db = Store()
    db.steps = ["1", "1h10m"]
    args = db, datetime(2020, 2, 11), "sfc", [], {10, 60, 70}, [503743]
    out, gaps = inventory(*args)
    assert len(out) == 2 and gaps == [(503743, None, 10)]
    db.steps = ["1", "1"]
    with pytest.raises(ValueError, match="unexpected catalogue"):
        inventory(*args)


def test_annual_catalogue_rejects_gaps_and_repeats(tmp_path):
    from calendar import monthrange
    from datetime import datetime
    import json
    from hybrid_wind.catalogue_check import check, expected
    from hybrid_wind.produce import digest

    folders = []
    for m in range(1, 13):
        start = datetime(2019, m, 1)
        days = monthrange(2019, m)[1]
        folder = tmp_path / str(m)
        folder.mkdir()
        folders.append(folder)
        groups = [
            dict(date=d, label=k, bytes=count, records=count, n_missing=0, missing=[])
            for (d, k), count in expected(start, days)
        ]
        sources = ["a" * 40, "b" * 40, start.isoformat(timespec="hours"), str(days), "fdb/5.21:v2"]
        (folder / "sources").write_text("\n".join(sources) + "\n")
        count = sum(g["records"] for g in groups)
        report = dict(
            begin=start.isoformat(),
            days=days,
            source=sources,
            groups=groups,
            missing=0,
            records=count,
            bytes=count,
        )
        path = folder / "catalogue.json"
        path.write_text(json.dumps(report))
        path.with_suffix(".json.ready").write_text(digest(path))
    result = check(2019, folders)
    assert result["entries"] == 6729 * 365 + 12 * 346
    assert result["distinct_keys"] == 6585 * 365 + 346
    with pytest.raises(ValueError, match="wrong month"):
        check(2019, folders[:-1] + folders[:1])
    groups[-1] = groups[-2]
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="checksum"):
        check(2019, folders)
    path.with_suffix(".json.ready").write_text(digest(path))
    with pytest.raises(ValueError, match="duplicated"):
        check(2019, folders)


def test_reserved_windows_are_complete_utc_days():
    from datetime import datetime, timedelta
    from hybrid_wind.holdout import planned_window

    start = datetime(2019, 1, 1)
    for i in range(365):
        planned_window(start + timedelta(days=i), 24)
    planned_window(start, 2)
    planned_window(datetime(2020, 2, 11), 24)
    for n in (2, 24):
        planned_window(datetime(2023, 1, 1), n)
        with pytest.raises(ValueError):
            planned_window(datetime(2023, 1, 2), n)
    for hours, n in [(1, 24), (24, 2), (24, 23), (-24, 24), (8760, 24)]:
        with pytest.raises(ValueError):
            planned_window(start + timedelta(hours=hours), n)
    with pytest.raises(ValueError):
        planned_window(start + timedelta(minutes=1), 24)


def test_point_year_calendar():
    from hybrid_wind.point_year import selection

    ends = np.arange("2019-01-01T01", "2020-01-01T01", dtype="datetime64[h]")
    (ix,) = selection(ends, "pilot")
    assert len(ix) == 120
    assert ix[0] == 0 and ix[-1] == 8759
    full = selection(ends, "year")
    assert list(map(len, full)) == [
        d * 24 for d in (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    ]
    np.testing.assert_array_equal(np.concatenate(full), np.arange(8760))
    with pytest.raises(AssertionError):
        selection(ends[:-1], "year")
    ends = np.arange("2023-01-01T01", "2024-01-01T01", dtype="datetime64[h]")
    (sample,) = selection(ends, "pilot", 2023)
    year = np.concatenate(selection(ends, "year", 2023))
    np.testing.assert_array_equal(year, np.arange(8758))
    assert len(sample) == 118 and np.isin(sample, year).all()
    assert ends[sample[-1]] == np.datetime64("2023-12-31T22")
    with pytest.raises(AssertionError):
        selection(ends, "year")
    with pytest.raises(ValueError):
        selection(ends, "year", 2020)


def test_station_replay_uses_dated_context_and_excludes_targets(monkeypatch):
    from hybrid_wind import holdout

    class GP:
        a, b, c = 1.0, 1.0, 1.0
        names = ["NWP_WSPEED_10M_AV", "TOPO_TPI_2000M"]

        def condition(self, x, y, policy):
            assert len(y) == len(x)
            assert np.max(x[:, 0]) < 9
            return np.nansum(x[:, 0] * y)

        def predict(self, z, x):
            return np.full(len(x), z), np.zeros(len(x)), np.ones(len(x))

    f = np.array([[[2.0, 0], [3.0, 1], [4.0, 2], [9.0, 3]]])
    obs = np.array([[1.0, 2.0, 3.0, 99.0]])
    monkeypatch.setattr(holdout, "station_inputs", lambda *args: (f, obs, ["A", "B", "C"]))
    dated = (["C", "A"], np.array([[3.0, 1.0]]), np.array([False, True]))
    res = holdout.station_control(GP(), {}, [0], dated=dated)
    assert res["mlwind"].item() == 20 and res["obs"].item() == 99
    assert res["dated"].item() == 14 and res["buffered"].item() == 2
    assert res["different"].item() == 0
    small = holdout.station_control(GP(), {}, [0], dated=dated, buffered_only=True)
    assert small["mu"].item() == 0 and small["sd"].item() == 1
    assert set(small) - set(res) == {"mu", "sd"}
    assert set(res) - set(small) == {"mlwind", "observed", "dated", "upper", "lower"}
    for key in set(res) & set(small):
        np.testing.assert_array_equal(res[key], small[key])
    with pytest.raises(ValueError):
        holdout.station_control(GP(), {}, [0], buffered_only=True)
    with pytest.raises(ValueError):
        holdout.station_control(GP(), {}, [0], dated=(["C", "C"], *dated[1:]))


def test_point_reference_preserves_weight_and_network():
    from hybrid_wind.reference_scores import point_methods

    a = np.arange(6.0).reshape(2, 3)
    data = dict(mlwind=a, observed=a + 1, dated=a + 2, buffered=a + 3, station_rea=2 * a)
    m = point_methods(data)
    np.testing.assert_array_equal(m["mlwind_blend"], 1.25 * a)
    np.testing.assert_array_equal(m["dated_blend"], 1.25 * a + 1.5)
    np.testing.assert_array_equal(m["buffered_blend"], 1.25 * a + 2.25)


def test_point_replay_exact_alignment():
    from hybrid_wind.point_year import compare

    days = dict(ids=["x"], excluded=["x", "y"], e=[1], n=[1], model_sha="frozen", tpi=[100])
    year = dict(
        days, ending_utc=np.arange(96), mlwind=np.arange(96)[:, None], dated_count=np.full(96, 119)
    )
    d = dict(
        days,
        ending_utc=np.arange(48, 72),
        mlwind=np.arange(48, 72)[:, None],
        context_count=np.full(24, 119),
    )
    np.testing.assert_array_equal(compare(year, d), np.arange(48, 72))
    for changed in [
        dict(d, context_count=np.full(24, 118)),
        dict(d, tpi=[90]),
        dict(d, ending_utc=d["ending_utc"] + 1),
    ]:
        with pytest.raises(AssertionError):
            compare(year, changed)


def test_catalogue_20_year_boundary_counts():
    from calendar import isleap
    from hybrid_wind.catalogue_check import archive, summarize

    years = []
    for y in range(2005, 2025):
        n = 365 + isleap(y)
        lack = 12 if y == 2005 else 0
        years.append(
            dict(
                year=y,
                days=n,
                hours=n * 24,
                entries=n * 6729 + 12 * 346 - lack,
                distinct_keys=n * 6585 + 346 - lack,
                listed_bytes=1,
            )
        )
    result = summarize(years)
    assert result["distinct_keys"] == 6585 * 7305 + 334 and result["hours"] == 175320
    with pytest.raises(ValueError, match="every calendar"):
        archive([None] * 239)
    with pytest.raises(ValueError, match="sequence"):
        summarize(years[:-1] + [years[0]])
    years[-1]["distinct_keys"] += 1
    with pytest.raises(ValueError, match="inconsistent"):
        summarize(years)


def test_vector_decomposition_without_hicar(tmp_path, capsys):
    from hybrid_wind.vector_effect import check

    path = tmp_path / "quarter.npz"
    np.savez(
        path,
        smn=np.ones(2, bool),
        e=[0, 100000],
        n=[0, 0],
        ending_utc=[1],
        measured=np.array([[[1.0, 1.0, 0.0], [1.0, 1.0, 0.0]]]),
        gp=np.ones((1, 2)),
        rea_u=np.zeros((1, 2)),
        rea_v=np.ones((1, 2)),
        hybrid_u=np.ones((1, 2)),
        hybrid_v=np.zeros((1, 2)),
    )
    check(path)
    text = capsys.readouterr().out
    assert (
        "magnitude pooled 0.0" in text
        and "direction pooled -1.414" in text
        and "vs_hicar" not in text
    )


def test_vertical_scope_rejects_influence_and_never_alters_input():
    from hybrid_wind.vertical_support import check

    z = np.arange(6.0)[:, None, None]
    target = z[:3] + 0.5
    raw = np.arange(6.0)[:, None]
    raw[-1] = 105.0
    copy = raw.copy()

    def column(v):
        return v[:, :, None]

    summary = check(z, target, raw, column)
    assert summary["count"] == 1 and summary["clearance_m"] == 1.5 and summary["levels"] == [1]
    np.testing.assert_array_equal(raw, copy)
    with pytest.raises(ValueError, match="stencil"):
        check(z, z[:5], raw, column)
    with pytest.raises(AssertionError):
        check(z, target, raw, lambda v: column(v) + v[-1])
    raw[0] = -111.0
    with pytest.raises(ValueError, match="low level"):
        check(z, target, raw, column)
    raw[0] = np.nan
    with pytest.raises(ValueError, match="invalid vertical"):
        check(z, target, raw, column)


def test_scoped_receipt_must_bind_the_correct_endpoint(tmp_path):
    from hybrid_wind.publish import preparation
    from hybrid_wind.reconcile import scoped_receipt
    from hybrid_wind.produce import START, HOUR, digest
    import json

    meta = dict(coordinator="a" * 40, hicar="b" * 40, hours=1, inputs=["grid", "left", "right"])
    assert preparation(tmp_path, START, meta) == {}
    with pytest.raises(ValueError, match="receipt"):
        preparation(tmp_path, START, meta, "c" * 40)
    row = dict(
        sha256="right",
        count=1,
        levels=[14],
        interfaces=100,
        clearance_m=1200.0,
        peak=105.0,
        valid=(START + HOUR).isoformat(),
    )
    r = dict(
        solver="a" * 40,
        hicar="b" * 40,
        preprocessor="c" * 40,
        hours=1,
        start=START.isoformat(),
        exceptions=[row],
    )
    file = tmp_path / "preparation.json"

    def bind():
        file.write_text(json.dumps(r, sort_keys=True) + "\n")
        file.with_suffix(".json.ready").write_text(digest(file))
        return preparation(tmp_path, START, meta, "c" * 40)

    receipt = bind()
    assert receipt["preparation"] == r
    assert scoped_receipt({}, START, meta) is None
    assert scoped_receipt(receipt, START, meta) == digest(file)
    with pytest.raises(ValueError, match="exception"):
        scoped_receipt(receipt, START, dict(meta, inputs=["grid", "right", "left"]))
    with pytest.raises(ValueError, match="damaged"):
        scoped_receipt(dict(receipt, preparation_sha256="x"), START, meta)
    with pytest.raises(ValueError, match="damaged"):
        scoped_receipt({"preparation": r}, START, meta)
    row["sha256"] = "left"
    with pytest.raises(ValueError, match="exception"):
        bind()
    row.update(sha256="right", clearance_m=0)
    with pytest.raises(ValueError, match="exception"):
        bind()


def test_station_day_sampling_keeps_calendar_and_common_site_weights():
    from hybrid_wind.day_sampling import designs, changes

    days = np.arange("2019", "2020", dtype="datetime64[D]")
    sample = dict(designs(days, draws=12))
    np.testing.assert_array_equal(np.flatnonzero(sample["first_days"]), [0, 90, 181, 273])
    for name, k in (("quarterly", 4), ("monthly", 12), ("four_per_month", 48)):
        w = sample[name]
        np.testing.assert_array_equal((w > 0).sum(1), [k] * 12)
        np.testing.assert_allclose(w.sum(1), 365)
        for ix in np.array_split(np.arange(12), 4):
            month = (days.astype("datetime64[M]") - np.datetime64("2019-01")).astype(int)
            subset = np.isin(month, ix)
            np.testing.assert_allclose(w[:, subset].sum(1), subset.sum())

    obs = np.zeros((48, 2))
    obs[:24, 1] = np.nan
    a = np.ones_like(obs)
    a[:24, 0] = -1
    b = np.full_like(obs, 0.75)
    result = changes(obs, a, b, np.array([[1, 1], [1, 0], [0, 1]]))
    np.testing.assert_allclose(result["hourly_mae"], [0.25, 0.25])
    np.testing.assert_allclose(result["mean_mae"], [-0.25, 0.25])
    with pytest.raises(ValueError, match="complete draw"):
        changes(obs, a, b, np.array([[1, 0]]))


def test_monthly_vector_reference_rejects_bad_mast_and_time(tmp_path):
    from datetime import datetime, timedelta
    from hybrid_wind.vector_month import aggregate

    start = datetime(2019, 1, 31, 23)
    file = tmp_path / "winds.csv"
    names = "station;termin;nat_abbr;fkl010z0;pi;mi;dq;dkl010z0;pi;mi;dq"
    rows = [
        f"{k};{start + timedelta(minutes=10 * i):%Y%m%d%H%M%S};{site};3;;;4;90;;;4"
        for k, site in enumerate(["ABC", "DEF"])
        for i in range(1, 7)
    ]

    def read(lines):
        file.write_text("\n".join([names, *lines]))
        return aggregate(file, ["DEF", "ABC"], start, 1)

    result = read(rows[::-1])
    np.testing.assert_allclose(result["measured"][0, 1], [3, -3, 0], atol=1e-14)
    np.testing.assert_array_equal(result["counts"], [[6, 6]])
    assert np.isnan(read(rows[1:])["measured"][0, 1]).all()
    assert np.isnan(read([rows[0].replace(";3;", ";;"), *rows[1:]])["measured"][0, 1]).all()
    for bad in (rows[0], rows[0].replace("ABC", "XYZ"), rows[0].replace("2019", "2018")):
        with pytest.raises(ValueError):
            read([*rows, bad])
    with pytest.raises(ValueError, match="sensor"):
        read(["2" + rows[0][1:], *rows[1:]])
    with pytest.raises(ValueError, match="quality"):
        read([rows[0][:-1] + "2", *rows[1:]])


def test_station_month_request_requires_exact_interval():
    from hybrid_wind.directions import retrieve
    from datetime import datetime

    ids = ",".join(f"S{i:02}" for i in range(19))
    for end, hours, sites in [
        (datetime(2020, 2, 1), 744, ids),
        (datetime(2019, 2, 2), 744, ids),
        (datetime(2019, 2, 1), 743, ids),
        (datetime(2019, 2, 1), 744, ""),
        (datetime(2024, 1, 1), 744, ids),
    ]:
        with pytest.raises(ValueError, match="verification month"):
            retrieve(end, hours, sites, month=True)


def test_monthly_vector_sources_bind_correct_times_and_counts(tmp_path):
    from hybrid_wind.vector_reference import month_data, COORD, HICAR, PLAN
    from hybrid_wind.produce import digest

    ids = np.array([f"S{i:02}" for i in range(19)])
    (tmp_path / "sources").write_text("\n".join([COORD, HICAR, "2", ",".join(ids)]))
    path = tmp_path / "sample.npz"
    ends = np.arange("2019-02-01T01", "2019-03-01T01", dtype="datetime64[h]")
    a = np.zeros((672, 19))
    count = np.full(a.shape, 6)

    def create(plan=PLAN):
        np.savez(
            path,
            ids=ids,
            sensor=ids,
            ending_utc=ends,
            plan_sha=plan,
            csv_sha="1" * 64,
            u=a,
            v=a,
            speed=a,
            measured=np.zeros((*a.shape, 3)),
            counts=count,
        )
        path.with_suffix(".npz.ready").touch()
        (tmp_path / "sample.sha256").write_text(digest(path) + "  sample.npz\n")

    create()
    assert month_data(tmp_path, 2, ids)[1] == digest(path)
    with pytest.raises(ValueError, match="incorrect"):
        month_data(tmp_path, 3, ids)
    with pytest.raises(ValueError, match="incorrect"):
        month_data(tmp_path, 2, ids[::-1])
    count[-1, -1] = 5
    create()
    with pytest.raises(ValueError, match="completeness"):
        month_data(tmp_path, 2, ids)
    ends[1] = ends[0]
    create()
    with pytest.raises(AssertionError):
        month_data(tmp_path, 2, ids)

    from hybrid_wind.vector_reference import REPLICA, PLANS

    (tmp_path / "sources").write_text("\n".join([REPLICA, HICAR, "2023-12", ",".join(ids)]))
    ends = np.arange("2023-12-01T01", "2023-12-31T23", dtype="datetime64[h]")
    a = np.zeros((742, 19))
    count = np.full(a.shape, 6)
    create()
    with pytest.raises(ValueError, match="observation source"):
        month_data(tmp_path, 12, ids, 2023)
    create(PLANS[2023])
    assert month_data(tmp_path, 12, ids, 2023)[1] == digest(path)
    with pytest.raises(ValueError, match="monthly vector source"):
        month_data(tmp_path, 12, ids)


def test_annual_manifest_allows_one_vector_archive_per_month(tmp_path):
    import pandas as pd
    from hybrid_wind.annual import check_folders

    t = np.arange("2019-01-01T01", "2020-01-01T01", dtype="datetime64[h]")
    days = pd.date_range("2019-01-01", periods=365, freq="D")
    f = pd.DataFrame(dict(sample=days.astype(str), vectors=days.astype(str)))
    check_folders(f, t)
    f["vectors"] = [str(tmp_path / str(i)) for i in days.month]
    for i in range(1, 13):
        (tmp_path / str(i)).mkdir()
        (tmp_path / str(i) / "sample.npz").touch()
    check_folders(f, t)
    f.loc[31, "vectors"] = f.loc[30, "vectors"]
    with pytest.raises(ValueError, match="calendar month"):
        check_folders(f, t)
    f.loc[31, "sample"] = f.loc[30, "sample"]
    with pytest.raises(ValueError, match="distinct daily"):
        check_folders(f, t)


def test_vector_review_keeps_scalar_and_rejects_new_discrepancies():
    from hybrid_wind.vector_reference import conflicts

    ids = np.array(["AAA", "GRE"])
    ends = np.array(["2019-02-03T21", "2019-02-03T22"], dtype="datetime64[h]")
    obs = np.array([[1.0, 3.7], [2.1, 0.4]])
    m = np.zeros((2, 2, 3))
    m[:, :, 0] = obs
    m[0, 1, 0] = 3.95
    m[1, 0, 0] = np.nan
    eligible = np.ones(obs.shape, dtype=bool)
    bad = conflicts(ids, ends, eligible, m, obs)
    np.testing.assert_array_equal(bad, [[False, True], [False, False]])
    assert obs[0, 1] == 3.7
    m[1, 1, 0] += 0.1
    with pytest.raises(ValueError, match="unreviewed"):
        conflicts(ids, ends, eligible, m, obs)
    m[:, :, 0] = obs
    with pytest.raises(ValueError, match="unreviewed"):
        conflicts(ids, ends, eligible, m, obs)


def test_keep_holdout_is_private_and_detects_conflict(tmp_path):
    from hybrid_wind.retain_holdout import keep
    from hybrid_wind.daily import sealed

    src = tmp_path / "sample.npz"
    dest = tmp_path / "private"
    src.write_bytes(b"validated sample")
    assert keep(dest, src, "source")
    assert not keep(dest, src, "source")
    assert sealed(dest, "sample").read_bytes() == src.read_bytes()
    assert dest.stat().st_mode & 0o077 == 0
    with pytest.raises(ValueError, match="conflicting"):
        keep(dest, src, "different source")
    src.write_bytes(b"changed")
    with pytest.raises(ValueError, match="conflicting"):
        keep(dest, src, "source")
    assert sealed(dest, "sample").read_bytes() == b"validated sample"


def test_readback_rechecks_each_hour_and_both_components(tmp_path):
    import netCDF4 as nc
    from hybrid_wind.retain_holdout import readback

    path = tmp_path / "product.nc"
    index = np.arange(48) % 2
    sample = dict(e=index * 250, n=(1 - index) * 250)
    with nc.Dataset(path, "w") as f:
        f.epsg = 2056
        f.createDimension("time", 24)
        for name in ["x", "y"]:
            f.createDimension(name, 2)
            f.createVariable(name, "f8", name)[:] = [0, 250]
        f.createVariable("station_support", "f4", ("y", "x"))[:] = 1
        for j, (var, key) in enumerate([("speed", "hybrid"), ("u", "hybrid_u"), ("v", "hybrid_v")]):
            data = np.arange(96).reshape(24, 2, 2) + j * 100
            f.createVariable(var, "f4", ("time", "y", "x"))[:] = data
            sample[key] = data[:, 1 - index, index]
    readback(path, sample)
    sample["hybrid_v"][-1, -1] += 1
    with pytest.raises(AssertionError):
        readback(path, sample)


def test_window_requires_shared_wind_and_adjacent_days():
    from datetime import datetime
    from hybrid_wind.window import common, SOURCE, HICAR, START, HOUR

    day = datetime(2019, 1, 2)
    i = (day - START) // HOUR + 1
    identity = (SOURCE, HICAR, "grid", "method")
    inputs = ["grid", *(str(i) for i in range(25)), "target", "a", "b", "c"]
    a = dict(first_hour=i - 24, hours=24, inputs=inputs, kind="historical_mlwind", forcing="direct")
    b = dict(a, first_hour=i, inputs=inputs.copy())
    b["inputs"][1] = a["inputs"][25]
    common((a, identity), (b, identity), day)
    for bad in (dict(b, first_hour=i + 1), dict(b, inputs=inputs), dict(b, kind="diagnostic_only")):
        with pytest.raises(ValueError, match="incompatible"):
            common((a, identity), (bad, identity), day)


def test_window_emits_bounded_dependencies_and_recovery(tmp_path):
    from hybrid_wind.window_plan import commands
    import subprocess

    setup = ("a" * 40, "b" * 64, "A,B")
    row = ("2019-01-02T00", "c" * 64, "1,1")
    lines = commands(*setup, [row, ("2019-01-03T00", *row[1:])], "run", [])
    subprocess.run(["bash", "-n"], input=lines, text=True, check=True)
    assert lines.count("--dependency=afterok:") == 5
    assert lines.count("--exclusive") == 2
    assert lines.count("submit_wind_stage weather") == 2
    assert lines.count("submit_wind_stage finish") == 2
    assert "check_slurm_partition.sh pp-short" in lines
    assert "sbatch -p pp-short" in lines
    for mode, jobs in [("solve", [4]), ("finish", [4, 5]), ("retain", [4, 5, 6])]:
        code = commands(*setup, [row], mode, jobs)
        assert "submit_wind_stage weather" not in code
        assert ("submit_wind_stage solve" in code) == (mode == "solve")
        assert "export CYCLE_JOB=4" in code
    with pytest.raises(ValueError):
        commands(*setup, [row] * 8, "run", [])
    with pytest.raises(ValueError):
        commands(*setup, [row], "finish", [])


def test_midnight_hashes_follow_both_shifted_predictors_and_context():
    from datetime import datetime, timedelta
    from hybrid_wind.daily import verify_halo
    from hybrid_wind.edges import compare, edges

    day = datetime(2019, 1, 1)
    next_day = day + timedelta(days=1)
    times = np.datetime64(day, "h") + np.arange(1, 25)
    a, b = [dict(ids=np.array(["ABC", "DEF"]), ending_utc=times + h) for h in (0, 24)]
    for k, shift in (("p1h_", -1), ("", 0), ("m1h_", 1)):
        for d, offset in ((a, 0), (b, 24)):
            d["NWP_WSPEED_" + k + "10M_AV"] = np.broadcast_to(
                (np.arange(24, dtype="f4") + offset + shift + 1)[:, None], (24, 2 + 265 * 370)
            )
    verify_halo(a, b)
    old = edges(a, day)
    compare(old, edges(b, next_day))
    for k in ["ids", "NWP_WSPEED_10M_AV", "NWP_WSPEED_p1h_10M_AV"]:
        changed = dict(b)
        changed[k] = b[k][::-1]
        with pytest.raises(AssertionError):
            verify_halo(a, changed)
        with pytest.raises(ValueError, match="midnight"):
            compare(old, edges(changed, next_day))
    with pytest.raises(AssertionError):
        edges(b, day)


def test_midnight_receipt_rejects_changed_source_or_damage(tmp_path):
    import json
    from datetime import datetime
    from hybrid_wind.edges import read, binding, SOURCE, HICAR, MODEL, digest

    day = datetime(2019, 1, 1)
    path = tmp_path / "20190101T00-24h.nc"
    path.with_suffix(".nc.ready").write_text("a" * 64)
    info = dict(
        filename=path.name,
        sha256="a" * 64,
        first_utc=day.isoformat(),
        stop_utc="2019-01-02T00:00:00",
        hours=24,
        coordinator=SOURCE,
        hicar=HICAR,
        policy="observed",
        cycle="cycle-123",
        cycle_sha256="b" * 64,
        model_sha256=MODEL,
    )
    record = path.with_suffix(".json")
    record.write_text(json.dumps(info))
    pair = dict(opening="c" * 64, closing="d" * 64)
    receipt = path.with_suffix(".edges.json")
    receipt.write_text(json.dumps(dict(binding(path, day), **pair)))
    receipt.with_suffix(".json.ready").write_text(digest(receipt))
    assert read(path, day) == pair
    record.write_text(json.dumps(dict(info, cycle="cycle-124")))
    with pytest.raises(ValueError, match="binding"):
        read(path, day)
    receipt.write_text("damaged")
    with pytest.raises(ValueError, match="receipt"):
        read(path, day)


def test_vector_factors_separate_speed_cancellation_and_direction():
    from hybrid_wind.vector_factors import effects

    # Three pure changes from the same vector. Only the second loses magnitude
    # while retaining the original hourly mean speed.
    a = np.array([1.0, 1.0, -2.0])
    z = np.zeros(3)
    parts = effects(z + 1, z, z + 2, z, np.array([1.0, 2.0, 2.0]), a, z)
    np.testing.assert_allclose(parts["speed"], [-1, 0, 0])
    np.testing.assert_allclose(parts["cancellation"], [0, -1, 0])
    np.testing.assert_allclose(parts["direction"], [0, 0, 2])
    with pytest.raises(ValueError, match="inconsistent"):
        effects(z + 1, z, z + 2, z, z + 1, a, z)


def test_turning_retention_handles_reversal_and_constant_bearing():
    from hybrid_wind.turning import retention

    u = np.array([[1, 2, 3, 4, 5, 6], [-1, -1, -1, 1, 1, 1]], dtype=float)[:, :, None]
    v = np.zeros_like(u)
    np.testing.assert_allclose(retention(u, v), [[1], [0]])
    np.testing.assert_allclose(retention(v, u), [[1], [0]])
    with pytest.raises(ValueError, match="six"):
        retention(u[:, :5], v[:, :5])
    with pytest.raises(ValueError, match="invalid"):
        retention(v, v)


def test_spread_mask_and_packing_fail_closed():
    from hybrid_wind.spread import pack, STEP, FILL

    support = np.array([[1.0, 0.5, 0.0]])
    widths = np.array([[[2.43, 1.0, 2.0]], [[1.24, 4.0, 1.0]]])
    codes = pack(widths, support)
    assert codes.dtype == np.uint16
    np.testing.assert_array_equal(codes[:, :, 1:], FILL)
    np.testing.assert_allclose(codes[:, :, 0] * STEP, widths[:, :, 0])
    for bad in [np.nan, 0.0, -1.0, STEP * FILL]:
        widths[0, 0, 0] = bad
        with pytest.raises(ValueError):
            pack(widths, support)


def test_spread_selected_hours_reopen_and_reject_drift(tmp_path):
    import netCDF4 as nc
    from hybrid_wind.spread import store, STEP

    out = tmp_path / "spread.nc"
    h = np.array([1, 2])
    scale = np.array([0.9, 1.3])
    widths = np.array([[[1.3012, 0.5, 0.153], [1.21, 2.28, 3.891]]] * 2)
    with nc.Dataset(tmp_path / "grid.nc", "w") as f:
        f.epsg = 2056
        for k, n in [("time", 3), ("bounds", 2), ("x", 3), ("y", 2)]:
            f.createDimension(k, n)
        for k in ("x", "y"):
            f.createVariable(k, "f8", k)[:] = np.arange(len(f.dimensions[k]))
        t = f.createVariable("time", "i4", "time")
        t.units = "hours since 2005-01-01 00:00:00 UTC"
        t.calendar = "proleptic_gregorian"
        t[:] = [1, 2, 3]
        f.createVariable("time_bounds", "i4", ("time", "bounds"))[:] = [[0, 1], [1, 2], [2, 3]]
        for k in ("context_count", "lag_fill"):
            f.createVariable(k, "i4", "time")[:] = [0, 1, 2]
        f.createVariable("station_support", "f4", ("y", "x"))[:] = [[1, 1, 0.9], [0, 1, 1]]
        assert store(out, f, h, "source", widths, scale)
        assert not store(out, f, h, "source", widths, scale)
        with nc.Dataset(out) as g:
            np.testing.assert_array_equal(g["time"][:], [2, 3])
            assert g["speed_half_width"][0, 0, 2] is np.ma.masked
            assert abs(g["speed_half_width"][0, 0, 0] - widths[0, 0, 0]) <= STEP / 2
        with pytest.raises(ValueError, match="metadata"):
            store(out, f, h, "other", widths, scale)
        with pytest.raises(ValueError, match="packing"):
            store(out, f, h, "source", widths * 2, scale)
        out.with_suffix(".nc.ready").write_text("damaged")
        with pytest.raises(ValueError, match="damaged"):
            store(out, f, h, "source", widths, scale)


def test_terrain_width_pooling_falls_back_and_respects_the_original_quantile():
    from hybrid_wind.network_spread import factors, terrain

    scores = np.arange(1, 31, dtype=float)
    groups = terrain(np.r_[np.zeros(20), np.full(10, 51.0)])
    pooled, flat, high, valley = factors(scores, groups)
    assert pooled == np.quantile(scores, 0.90, method="higher")
    assert flat <= pooled < high and valley == pooled
    groups[-1] = 2
    assert factors(scores, groups)[-1] == pooled
    np.testing.assert_array_equal(factors(scores, np.zeros(30)), np.full(4, pooled))
    np.testing.assert_array_equal(factors(scores[::-1], groups[::-1]), factors(scores, groups))
    with pytest.raises(ValueError):
        factors(scores[:9], groups[:9])
    with pytest.raises(ValueError):
        factors(scores * float("nan"), groups)


def test_exceedance_uses_physical_threshold_and_matches_posterior_quantiles():
    from types import SimpleNamespace
    from hybrid_wind.exceedance import probability, latent
    from hybrid_wind.variance import intervals

    gp = SimpleNamespace(a=10.0, b=2.0, c=1.0)
    mu = latent(gp, np.array([4.0, 6.0]))
    sd = np.array([1.0, 2.0])
    lo, hi = intervals(gp, mu, sd)
    for threshold, p in [
        (lo, 0.95),
        (hi, 0.05),
        (np.array([4.0, 6.0]), 0.5),
        (-1.0, 1.0),
        (10.0, 0.0),
    ]:
        np.testing.assert_allclose(probability(gp, mu, sd, threshold), p)
    with pytest.raises(ValueError):
        probability(gp, mu, sd * 0, 8.0)


def test_exceedance_means_use_paired_support_and_zero_wind_limit():
    from types import SimpleNamespace
    from hybrid_wind.exceedance import assess

    gp = SimpleNamespace(a=16.0, b=1.0, c=1.0)
    y = np.array([[8.0, 9.0], [9.0, np.nan]])
    z = np.zeros_like(y)
    table, bins, _, _ = assess(
        gp, y, np.array([60.0, -60.0]), z + 8, z, z + 1, dict(gp=z + 8, hybrid=z + 16)
    )
    gp_row = table[
        (table.centre == "gp") & (table.group == "all") & (table.method == "probability")
    ].iloc[0]
    assert gp_row.observed == 2 and gp_row.expected == 1.5 and gp_row.n == 3
    assert gp_row.brier == 0.25 and gp_row.site_mae == 0.25
    assert bins[(bins.group == "all") & (bins.centre == "hybrid")].iloc[0].estimate == 1


def test_bias_persistence_matches_by_start_hour_and_requires_every_month():
    from hybrid_wind.persistence import support

    a = np.ones((8760, 2))
    b = a.copy()
    a[0:41, 0] = np.nan
    b[40:75, 0] = np.nan
    b[31 * 24 : 31 * 24 + 67, 1] = np.nan
    first = np.arange(len(a))
    second = first + 24 * (first >= (31 + 28) * 24)
    mask, keep = support(a, b, first, second)
    np.testing.assert_array_equal(mask.sum(axis=0), [8685, 8693])
    np.testing.assert_array_equal(keep, [False, True])
    with pytest.raises(AssertionError):
        support(a, b, first, first)


def test_window_requires_anchor_and_checks_the_other_side(tmp_path, monkeypatch):
    from datetime import datetime, timedelta
    from hybrid_wind import window

    start = datetime(2019, 3, 31)
    prev = start - timedelta(days=1)
    after = start + timedelta(days=1)
    weather = tmp_path / "weather.npz"
    np.savez(weather, x=1)
    monkeypatch.setattr(window, "edges", lambda data, day: dict(opening="A", closing="B"))
    pairs = {prev: dict(closing="A"), after: dict(opening="B")}
    monkeypatch.setattr(window, "read", lambda path, day: pairs[day])
    paths = [window.product(tmp_path, day) for day in (prev, after)]
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
    paths[1].touch()
    assert window.neighbours(tmp_path, start, weather, "next") == [(after, paths[1])]
    with pytest.raises(FileNotFoundError):
        window.neighbours(tmp_path, start, weather, "previous")
    paths[0].with_suffix(".json").touch()
    with pytest.raises(FileNotFoundError):
        window.neighbours(tmp_path, start, weather, "next")
    paths[0].touch()
    for anchor in ["next", "previous"]:
        assert len(window.neighbours(tmp_path, start, weather, anchor)) == 2
    for day, key, anchor in [(prev, "closing", "next"), (after, "opening", "previous")]:
        saved = pairs[day][key]
        pairs[day][key] = "X"
        with pytest.raises(ValueError, match="midnight"):
            window.neighbours(tmp_path, start, weather, anchor)
        pairs[day][key] = saved


def test_backward_window_has_ordered_dependencies_and_separate_weather_stage():
    from hybrid_wind.window_plan import commands
    import subprocess

    setup = ("a" * 40, "b" * 64, "A,B")
    rows = [(f"2019-03-{day}T00", "c" * 64, "1,1") for day in (30, 31)]
    code = commands(*setup, rows, "run", [], anchor="next", shared=True)
    subprocess.run(["bash", "-n"], input=code, text=True, check=True)
    assert code.index("BEGIN=2019-03-31") < code.index("BEGIN=2019-03-30")
    assert code.count("--dependency=afterok:") == 5 and "ANCHOR=next" in code
    assert code.count("--mem=24G --time=00:50:00 --cpus-per-task=8") == 2
    assert "--exclusive" not in code
    only = commands(*setup, rows[1:], "weather", [], anchor="next")
    assert only.count("submit_wind_stage ") == 1 and "submit_wind_stage weather" in only
    with pytest.raises(ValueError):
        commands(*setup, rows, "weather", [])
    with pytest.raises(ValueError):
        commands(*setup, rows, "run", [], anchor="ignore")


def test_verified_year_rejects_partial_grids_and_unbound_samples(tmp_path):
    from hybrid_wind.year_samples import present

    grid, folder = tmp_path / "day.nc", tmp_path / "stations"
    folder.mkdir()
    assert not present(grid, folder)
    for ext in [".nc", ".nc.ready", ".json", ".edges.json", ".edges.json.ready"]:
        grid.with_suffix(ext).touch()
    with pytest.raises(ValueError, match="incomplete publication"):
        present(grid, folder)
    for f in ["sample.npz", "sample.npz.ready", "sample.sha256", "sources"]:
        (folder / f).touch()
    assert present(grid, folder)
    grid.with_suffix(".edges.json.ready").unlink()
    with pytest.raises(ValueError, match="incomplete publication"):
        present(grid, folder)


def test_daily_monthly_roundoff_only_applies_to_observed_vector_components():
    from hybrid_wind.vector_reference import compare_reports

    a = np.array([[[1.0, 0.8, 0.6], [np.nan, np.nan, np.nan]]])
    b = a.copy()
    b[0, 0, 1] += 4e-15
    assert 0 < compare_reports(a, b) < 1e-12
    for component, delta in [(0, 4e-15), (1, 2e-12), (2, np.nan)]:
        b = a.copy()
        b[0, 0, component] += delta
        with pytest.raises(AssertionError):
            compare_reports(a, b)


def test_year_selection_checks_gaps_months_and_checksum(tmp_path):
    from hybrid_wind.year_samples import select, key, DATES, digest, quarters, hour_rows, available
    import json

    file = tmp_path / "selection.json"
    marker = tmp_path / "selection.json.ready"
    full = {key(d): ["a" * 64, "b" * 64] for d in DATES}
    file.write_text(json.dumps(full))
    marker.write_text(digest(file))
    assert len(select(file, DATES[0], 365)) == 365
    np.testing.assert_array_equal(hour_rows(select(file, DATES[0], 365)), np.arange(8760))
    first = quarters(file, "first")
    second = quarters(file, "second")
    assert [d.month for d, _, _ in first] == [1, 4, 7, 10]
    assert all(d.day == 1 for d, _, _ in first)
    np.testing.assert_array_equal(hour_rows(second), hour_rows(first) + 24)
    np.testing.assert_array_equal(
        hour_rows(quarters(file, "both")), np.union1d(hour_rows(first), hour_rows(second))
    )
    pair = quarters(file, "fifth_sixth")
    assert [d.day for d, _, _ in pair] == [5, 6] * 4
    np.testing.assert_array_equal(
        hour_rows(quarters(file, "six")),
        np.union1d(hour_rows(quarters(file, "four")), hour_rows(pair)),
    )
    third = quarters(file, "third")
    extra = quarters(file, "seventh_eighth")
    assert [d.day for d, _, _ in extra] == [7, 8] * 4
    np.testing.assert_array_equal(
        hour_rows(quarters(file, "eight")),
        np.union1d(hour_rows(quarters(file, "six")), hour_rows(extra)),
    )
    np.testing.assert_array_equal(hour_rows(third), hour_rows(first) + 48)
    np.testing.assert_array_equal(
        hour_rows(quarters(file, "three")),
        np.union1d(hour_rows(quarters(file, "both")), hour_rows(third)),
    )
    with pytest.raises(ValueError, match="ordered unique"):
        hour_rows(first + first)
    assert [r[0].month for r in select(file, DATES[89], 2)] == [3, 4]
    with pytest.raises(ValueError):
        select(file, DATES[-1], 2)
    del full[key(DATES[91])]
    file.write_text(json.dumps(full))
    with pytest.raises(ValueError, match="damaged selection"):
        select(file, DATES[0], 1)
    marker.write_text(digest(file))
    assert len(select(file, DATES[89], 2)) == 2
    assert quarters(file, "first") == first
    np.testing.assert_array_equal(
        hour_rows(available(file)), np.delete(np.arange(8760), np.s_[91 * 24 : 92 * 24])
    )
    with pytest.raises(ValueError, match="missing daily"):
        quarters(file, "both")
    with pytest.raises(ValueError, match="missing daily"):
        select(file, DATES[0], 365)


def test_archive_anchors_are_optional_only_outside_the_target(tmp_path, monkeypatch):
    from hybrid_wind import window

    weather = tmp_path / "weather.npz"
    np.savez(weather, x=1)
    monkeypatch.setattr(window, "edges", lambda data, day: dict(opening="A", closing="B"))
    last = window.STOP - 24 * window.HOUR
    assert window.neighbours(tmp_path, window.START, weather, "previous") == []
    assert window.neighbours(tmp_path, last, weather, "next") == []
    for start, anchor in [(window.START, "next"), (last, "previous")]:
        with pytest.raises(FileNotFoundError):
            window.neighbours(tmp_path, start, weather, anchor)


def test_historical_windows_keep_a_separate_destination_and_calendar(tmp_path):
    from hybrid_wind.window_plan import commands, request, START, STOP, HOUR

    setup = ("a" * 40, "b" * 64, "NONE", [("2005-01-01T00", "c" * 64, "20,21")])
    script = commands(*setup, "run", [])
    assert "WIND_STREAM=historical" in script and "TEST_SITES=NONE" in script
    assert "/calendar_pilot_27e992e/2005/01/20050101T00-24h.nc" in script
    assert "/pilot_27e992e/" not in script
    assert "20050101T00-24h.edges.json.ready" in script
    assert "20050101T00-24h.nc.ready" in script
    assert "20050101T00-24h.json" in script
    assert "test ! -e" not in commands(*setup, "finish", [1, 2])
    with pytest.raises(ValueError):
        commands(*setup, "retain", [1, 2, 3])
    with pytest.raises(ValueError):
        request(tmp_path, START, 1)
    for day, count in [
        (START - 24 * HOUR, 1),
        (STOP, 1),
        (STOP - 24 * HOUR, 2),
        (START + HOUR, 1),
        (START, 8),
    ]:
        with pytest.raises(ValueError):
            request(tmp_path, day, count, historical=True)


def test_station_operators_interpolate_linear_fields_and_only_search_inner_grid():
    from hybrid_wind.neighbourhood import cells, weights, CENTRE

    grid = np.arange(8) * 250
    e, n = np.array([805, 770]), np.array([643, 780])
    j, i = cells(grid, grid, e, n)
    x, y = grid[i], grid[j]
    tpi = np.full_like(x, 50)
    tpi[:, 0] = 100
    tpi[:, 6] = 99
    w = weights(x, y, e, n, tpi, np.array([100, 50]))
    np.testing.assert_array_equal(w["nearest"].argmax(1), [CENTRE, CENTRE])
    np.testing.assert_array_equal(w["terrain"].argmax(1), [6, CENTRE])
    np.testing.assert_allclose(np.sum((x + 2 * y) * w["bilinear"], axis=1), e + 2 * n)
    with pytest.raises(ValueError):
        cells(grid, grid, e * 0, n)


def test_neighbourhood_counts_strict_exceedances_and_matches_mean_hours():
    from hybrid_wind.neighbourhood import bounds

    y = np.array([[10, np.nan], [6, 8]])
    wind = np.array([[[8, 7], [8, 100]], [[6, 7], [9, 10]]])
    result = bounds(y, wind)
    assert result["pairs"] == 3 and result["unresolved"] == result["strong"] == 1
    assert result["mean_high"] == result["mean_low"] == 1
    assert result["below"] == result["above"] == 1


def test_neighbourhood_requires_exact_grid_reference_and_correct_day():
    from hybrid_wind.neighbourhood_score import match

    meta = dict(ids=["A"], e=[0], n=[0], tpi=[0])
    t = np.arange("2019-01-01T01", "2019-01-03T01", dtype="datetime64[h]")
    s = dict(
        **meta, ending_utc=t, wind=np.ones((48, 1, 25, 3)), products=np.array(["first", "last"])
    )
    v = np.ones((24, 1))
    d = dict(**meta, ending_utc=t[24:], hybrid=v, hybrid_u=v, hybrid_v=v, product_sha="last")
    assert match(s, d).shape == (24, 1, 25, 3)
    with pytest.raises(AssertionError):
        match(s, dict(d, product_sha="first"))
    with pytest.raises(AssertionError):
        match(s, dict(d, hybrid_u=v * 0))


def test_column_increment_matches_full_balance_before_projection(monkeypatch):
    from hybrid_wind import solver
    from hybrid_wind.stages import increment

    rng = np.random.default_rng(7)
    z = np.arange(4)[:, None, None] * 12 + np.ones((1, 3, 4)) * 100
    mesh = Terrain(z, (z[:-1] + z[1:]) / 2, 250)
    endpoints = [
        Wind(*(rng.normal(size=(3, 3, 4)) for _ in range(3)), np.ones((3, 3, 4))) for _ in range(2)
    ]
    endpoints[0].u[:, 0, 0] = 0
    endpoints[0].v[:, 0, 0] = 0
    pair = np.array([mesh.at10(w) for w in endpoints])
    speed = np.hypot(pair[:, 0], pair[:, 1])
    target = rng.random((3, 4)) * 7
    expected = increment(pair, target, mesh.mix, mesh.agl)
    monkeypatch.setattr(solver, "project", lambda flux, *args, **kwargs: flux)
    for i, w in enumerate(endpoints):
        adjusted = target * speed[i] / np.maximum(speed.mean(0), 1e-6)
        state, _ = mesh.balance(w, adjusted, 0.75, increments=True)
        np.testing.assert_allclose(mesh.at10(state), expected[i], atol=1e-12, rtol=0)


def test_stage_changes_distinguish_events_and_false_alarms():
    from hybrid_wind.stage_score import crossings

    obs = np.array([9, 10, 8, 7, np.nan])
    before = np.array([9, 8, 10, 5, 7])
    after = np.array([8, 9, 7, 9, 10])
    assert crossings(obs, before, after) == dict(
        hits_lost=1, hits_added=1, false_removed=1, false_added=1
    )


def test_stage_rotation_keeps_time_and_sites_separate():
    from hybrid_wind.stages import average

    pair = np.array([[[1, 0, 0], [0, 3, 2]], [[-1, 0, 0], [0, 3, -2]]])
    sine = np.array([0, 1, 0])
    result = average(pair, sine, np.array([1, 0, 1]))
    np.testing.assert_allclose(result, [[1, 0, 0], [3, 3, 0], [2, 0, 0]])


def test_relaxation_needs_surface_support_and_downward_increment():
    from hybrid_wind.relaxation import supported

    initial = np.array([8, 8, 8, 8, 8, 8, 8])
    gp = np.array([9, 8, 4, 4, 4, 4, 4])
    surface = np.array([11, 8, 2, 4, 6, 8, 11])
    np.testing.assert_array_equal(
        supported(initial, gp, surface), [0.75, 0.75, 0.75, 0.75, 0.625, 0.5, 0.5]
    )


def test_rescaling_matches_direct_two_endpoint_update_including_calm_and_turning():
    from hybrid_wind.relaxation import rescale
    from hybrid_wind.stages import average, increment

    rng = np.random.default_rng(42)
    pair = rng.normal(size=(2, 2, 19))
    pair[:, :, 0] = 0
    pair[0, :, 1] = -pair[1, :, 1]
    target = rng.random(19) * 8
    target[2] = 0
    agl = np.broadcast_to(np.array([6.0, 18.0])[:, None], (2, 19))
    mask = np.full(19, 1 / 3)
    initial = average(pair, np.zeros(19), np.ones(19))
    adjusted = average(increment(pair, target, mask, agl), np.zeros(19), np.ones(19))
    for f in (0.0, 0.5, 0.75, 1.0, rng.random(19)):
        speed = np.hypot(pair[:, 0], pair[:, 1])
        goal = target * speed / np.maximum(speed.mean(0), 1e-6)
        scale = (goal - speed) / np.hypot(speed, 0.5) * f * (2 + np.exp(-0.08)) / 3
        expected = average(pair * (1 + scale[:, None]), np.zeros(19), np.ones(19))
        np.testing.assert_allclose(rescale(initial, adjusted, f), expected, rtol=0, atol=1e-12)
    with pytest.raises(ValueError):
        rescale(initial, adjusted, 1.001)


def test_historical_restart_rejects_orphans_and_checks_joins(tmp_path, monkeypatch):
    from hybrid_wind import restart_check as r

    a = r.START
    b, d = a + 24 * r.HOUR, a + 72 * r.HOUR
    assert r.check_layout(tmp_path, set()) == 0
    predictors = {
        a: {"opening": "x", "closing": "h"},
        b: {"opening": "h", "closing": "y"},
        d: {"opening": "z", "closing": "w"},
    }
    monkeypatch.setattr(r, "read", lambda path, day: predictors[day])
    for day in (a, b, d):
        p = r.product(tmp_path, day)
        p.parent.mkdir(parents=True, exist_ok=True)
        for ext in [".nc", ".nc.ready", ".json", ".edges.json", ".edges.json.ready", ".lock"]:
            p.with_suffix(ext).touch()
    assert r.check_layout(tmp_path, {a, b, d}) == 1
    predictors[b]["opening"] = "wrong"
    with pytest.raises(ValueError, match="midnight"):
        r.check_layout(tmp_path, {a, b, d})
    with pytest.raises(ValueError, match="unexpected"):
        r.check_layout(tmp_path, {a, b})
    p.with_suffix(".edges.json.ready").unlink()
    with pytest.raises(ValueError, match="partial"):
        r.check_layout(tmp_path, {a, b, d})
    path = tmp_path / "interrupted"
    path.mkdir()
    (path / ".transfer-incomplete").touch()
    with pytest.raises(ValueError, match="unexpected"):
        r.check_layout(path, set())


def test_calendar_blocks_retain_no_data_for_2023_training_margin():
    from hybrid_wind.reference_scores import calendar_days
    from hybrid_wind.annual import paired_changes

    y = np.ones((8758, 2))
    y[-1] = 2
    full = calendar_days(y, 2023)
    np.testing.assert_array_equal(full[:-2], y)
    assert np.isnan(full[-2:]).all()
    points = np.array([0, 100000])
    out = paired_changes(full, full + 1, full, points, points, seed=2023, draws=10)
    np.testing.assert_allclose(out[["change", "low", "high"]], 1)
    with pytest.raises(ValueError):
        calendar_days(full, 2023)
    with pytest.raises(ValueError):
        calendar_days(y, 2019)


def test_hicar_comparison_keeps_cold_start_separate():
    from hybrid_wind.independent_check import attach, GRID
    from hybrid_wind.retain_holdout import HICAR

    ends = np.datetime64("2019-12-30T00") + np.arange(1, 25).astype("timedelta64[h]")
    coordinates = dict(ids=["a"], excluded=["a"], e=[1], n=[2], ending_utc=ends)
    field = np.ones((24, 1))
    h = dict(
        **coordinates,
        hicar=field,
        hicar_u=field,
        hicar_v=0 * field,
        spinup=True,
        archives=["a", "b"],
        segments=["c", "d"],
        grid_sha=GRID,
        hicar_commit=HICAR,
    )
    d = dict(**coordinates, obs=field)
    attach(d, h)
    assert d["spinup"]
    with pytest.raises(ValueError, match="provenance"):
        attach(d, dict(h, spinup=False))
    ends[7] = ends[6]
    with pytest.raises(AssertionError):
        attach(d, h)


def test_hicar_initial_record_is_never_an_hourly_average():
    from hybrid_wind.dense import segment_rows, WIND_FIELDS

    t = np.arange(-48, -35)
    fields = {k: np.ma.masked_all((13, 2)) for k in WIND_FIELDS}
    rows = segment_rows(t, -48, True, fields)
    np.testing.assert_array_equal(t[rows], np.arange(-47, -35))
    with pytest.raises(AssertionError):
        segment_rows(t[1:], -48, True, fields)
    with pytest.raises(AssertionError):
        segment_rows(t, -48, False, fields)
    fields[WIND_FIELDS[-1]][0, 0] = 0
    with pytest.raises(ValueError, match="empty initial"):
        segment_rows(t, -48, True, fields)
    np.testing.assert_array_equal(segment_rows(t[1:], -48, False, fields), np.arange(12))


def test_reserved_comparison_preserves_hour_gaps_and_monthly_rule():
    from hybrid_wind.paired_years import common

    first = dict(
        ids=["a", "b"],
        e=[2, 3],
        n=[4, 5],
        tpi=[0, 0],
        model_sha="x",
        excluded=["a", "b"],
        ending_utc=np.datetime64("2019-01-01T01") + np.arange(8760),
    )
    second = dict(first, ending_utc=np.datetime64("2023-01-01T01") + np.arange(8758))
    left, right = np.ones((8760, 2), bool), np.ones((8758, 2), bool)
    left[-74:-38, 1] = False
    right[-36:, 1] = False
    right[30, 0] = False
    mask, keep = common(first, second, left, right)
    np.testing.assert_array_equal(mask.sum(0), [8757, 8686])
    np.testing.assert_array_equal(keep, [True, True])
    # There are now 73 unavailable hours plus the two excluded end hours in December.
    left[-75, 1] = False
    np.testing.assert_array_equal(common(first, second, left, right)[1], [True, False])
    with pytest.raises(AssertionError):
        common(first, dict(second, ids=["b", "a"]), left, right)
    with pytest.raises(AssertionError):
        common(first, dict(second, ending_utc=second["ending_utc"] + 1), left, right)


def test_vector_months_match_only_eligible_ending_hours():
    from hybrid_wind.vector_month import span
    from hybrid_wind.point_year import selection

    for year in [2019, 2023]:
        ends = np.datetime64(f"{year}-01-01T01") + np.arange(8760)
        for month, ix in enumerate(selection(ends, "year", year), 1):
            start, n = span(year, month)
            np.testing.assert_array_equal(np.datetime64(start, "h") + np.arange(1, n + 1), ends[ix])
    with pytest.raises(ValueError):
        span(2020, 12)


def test_replication_binds_both_annual_controls():
    from hybrid_wind.holdout import MODEL, SOURCE
    from hybrid_wind.holdout_score import check_replication
    from hybrid_wind.point_year import PLANS

    good = np.array([[True, False], [True, True]])
    smn = np.array([True, False])
    times = np.datetime64("2023-01-01T01") + np.arange(3)
    point = dict(
        ids=np.array(["A", "B"]),
        excluded=np.array(["A", "B", "C"]),
        ending_utc=times,
        plan_sha=PLANS[2023],
        dated_count=np.array([115, 116, 117]),
        point_count=np.array([120, 121, 123]),
        obs=np.arange(6).reshape(3, 2),
        mlwind=np.ones((3, 2)),
        station_rea=np.zeros((3, 2)),
        **{k: np.arange(2) for k in ("e", "n", "tpi")},
    )
    wind = dict(
        ids=point["ids"][smn],
        ending_utc=times,
        plan_sha=PLANS[2023],
        good=good[:, smn],
        measured=np.ones((3, 1, 3)),
        month_sha=["jan"],
    )
    d = {k: v[:2] if isinstance(v, np.ndarray) else v for k, v in point.items()}
    d.update(
        excluded=point["excluded"],
        smn=smn,
        obs=np.where(good, point["obs"][:2], np.nan),
        context_count=point["dated_count"][:2],
        measured=np.ones((2, 2, 3)),
        observations_sha="jan",
        model_sha=MODEL,
        source=SOURCE,
    )
    check_replication(d, good, point, wind)
    for key in ("mlwind", "context_count", "measured", "obs", "ending_utc"):
        with pytest.raises(AssertionError):
            check_replication({**d, key: d[key] + 1}, good, point, wind)


def test_network_history_matches_nonleap_interval_starts():
    from hybrid_wind.network_history import align

    ending = np.arange("2005-01-01T01", "2025-01-01T01", dtype="datetime64[h]")
    rows = align(ending)
    assert rows.shape == (20, 8760)
    assert ending[rows[-1, 59 * 24 - 1]] == np.datetime64("2024-02-29T00")
    assert ending[rows[-1, 59 * 24]] == np.datetime64("2024-03-01T01")
    assert ending[rows[-1, -1]] == np.datetime64("2025-01-01T00")
    ending[rows[3, 12]] += np.timedelta64(1, "h")
    with pytest.raises(AssertionError):
        align(ending)


def test_local_loo_evidence_is_clipped_and_shrinks_without_support():
    from hybrid_wind.residual_screen import evidence

    near = np.array([[0.0, 0.0, 0.0]])
    query = np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 100.0], [30000.0, 0.0, 0.0], [1e6, 0.0, 0.0]])
    v = evidence(near, query, np.array([15.0]))
    assert v[0] == 0.8 and v[0] > v[1] > v[-1]
    assert v[1] == v[2]
    np.testing.assert_array_equal(evidence(near, query, np.array([-4.0])), -v)
    with pytest.raises(ValueError):
        evidence(near, query, np.array([np.nan]))


def test_residual_screen_preserves_light_upward_and_unsupported_corrections():
    from hybrid_wind.residual_screen import fraction

    wind = np.array([6.0, 8.0, 10.0, 10.0, 10.0, 10.0, 10.0])
    target = np.array([0.0, 6.0, 8.0, 11.0, 10.0, 5.0, 5.0])
    support = np.array([2.0, 2.0, 2.0, 2.0, 2.0, -1.0, 0.25])
    np.testing.assert_allclose(
        fraction(wind, target, support), [0.75, 0.625, 0.5, 0.75, 0.75, 0.75, 0.70]
    )
    with pytest.raises(ValueError):
        fraction(wind, target, support[:1])


def test_conditional_table_prior_and_trilinear_interpolation():
    from hybrid_wind.conditional import correct, fit, PRIOR

    a = np.ones(100)
    table = fit(a, a, a * 0, a * 2)
    assert table[2].sum() == len(a)
    assert table[2, 2, 6, 3] == len(a)
    mu, sd = correct(table, a, a, a * 0, a * 0, a)
    np.testing.assert_allclose(mu, 2 * len(a) / (len(a) + PRIOR))
    np.testing.assert_allclose(sd, np.sqrt((4 * len(a) + PRIOR) / (len(a) + PRIOR) - mu**2))
    half, _ = correct(table, a, a, a * 50, a * 0, a)
    np.testing.assert_allclose(half, mu / 2)
    empty, unit = correct(table, a, a, a * 500, a * 0, a)
    np.testing.assert_array_equal(empty, a * 0)
    np.testing.assert_array_equal(unit, a)
    for bad in [a * np.nan, np.array([])]:
        with pytest.raises(ValueError):
            fit(a, a, a, bad)
    with pytest.raises(ValueError):
        correct(table, a, a, a, a, a * 0)


def test_calibration_quarter_is_by_interval_start_with_week_gap():
    from hybrid_wind.conditional import blocks

    ends = np.arange("2020-01-01T01", "2021-01-01T01", dtype="datetime64[h]")
    parts = list(blocks(ends))
    assert len(parts) == 4
    np.testing.assert_array_equal(sum(test.astype(int) for _, test in parts), 1)
    for train, test in parts:
        assert not (train & test).any()
        loc = np.flatnonzero(test)
        assert not train[max(0, loc[0] - 168) : loc[-1] + 169].any()
    assert ends[parts[0][1]][-1] == np.datetime64("2020-04-01T00")
    with pytest.raises(ValueError):
        list(blocks(ends[:-1] - np.timedelta64(1, "h")))


def test_conditional_scores_pair_missing_records_and_threshold():
    from hybrid_wind.conditional_score import losses

    y = np.array([[8.0, 10.0], [9.0, np.nan]])
    speed = np.array([[7.0, 9.0], [10.0, 1.0]])
    p = np.array([[0.1, 0.9], [0.8, 1.0]])
    result = losses(y, (speed, speed - 1, speed + 1, p))
    assert result["hits"] == 2 and result["false"] == 0
    assert result["n"] == 3 and result["coverage"] == 1
    assert result["brier"] == pytest.approx(0.02)
    assert result["frequency_mae"] == pytest.approx(0.075)
    with pytest.raises(ValueError):
        losses(y, (speed, speed - 1, speed + 1, p * 2))


def test_transferred_calibration_excludes_first_week(monkeypatch):
    from hybrid_wind import conditional_transfer as transfer

    ends = np.arange("2020-01-01T01", "2021-01-01T01", dtype="datetime64[h]")
    start = ends - np.timedelta64(1, "h")
    ends = ends[start.astype("datetime64[D]") != np.datetime64("2020-02-29")][:-2]
    flag = {}

    def record(data, train):
        flag["ends"] = data["ending"][train]
        return np.zeros(3)

    monkeypatch.setattr(transfer, "learn", record)
    transfer.train({"ending": ends})
    assert flag["ends"][0] == np.datetime64("2020-01-08T01")
    assert flag["ends"][-1] == np.datetime64("2020-12-31T22")
    with pytest.raises(ValueError):
        transfer.train({"ending": ends[:-1]})


def test_conditional_replay_cannot_change_production_or_mix_fold_tables(tmp_path, monkeypatch):
    from hybrid_wind import conditional_grid as mod
    from hybrid_wind.history import predict
    from hybrid_wind.produce import digest
    from hybrid_wind.replay import save

    file = tmp_path / "tables.npz"
    save(file, q1=np.array([1]), q3=np.array([3]))
    sha = digest(file)
    file.rename(tmp_path / (sha + ".npz"))
    file.with_suffix(".npz.ready").rename(tmp_path / (sha + ".npz.ready"))
    monkeypatch.setattr(mod, "FOLDS", sha)
    assert mod.table_for(tmp_path, "2020-02-11")[0].item() == 1
    assert mod.table_for(tmp_path, "2020-07-15")[0].item() == 3
    with pytest.raises(ValueError):
        mod.table_for(tmp_path, "2023-01-01")
    with pytest.raises(ValueError):
        mod.hours("all")
    with pytest.raises(ValueError, match="isolated replay"):
        predict(None, None, None, None, correction=np.zeros(1))


def test_grid_calibration_overlap_rejects_changed_components():
    from hybrid_wind.conditional_grid_score import overlap

    static = dict(
        ids=np.array(["A", "B"]), tpi=[1, 2], revision="c", control_sha="p", table_sha="v"
    )
    full = dict(static, ending_utc=np.datetime64("2020-02-11T01") + np.arange(24))
    for k in [
        "control_speed",
        "control_u",
        "control_v",
        "trial_speed",
        "trial_u",
        "trial_v",
        "conditional",
        "lower",
        "upper",
        "speed",
        "peak",
    ]:
        full[k] = np.arange(48).reshape(24, 2)
    pilot = {k: (v if k in static else v[1:2]) for k, v in full.items()}
    overlap(full, pilot)
    for k in ["trial_u", "trial_v", "trial_speed", "upper", "lower", "control_speed", "ending_utc"]:
        with pytest.raises(AssertionError):
            overlap(full, {**pilot, k: pilot[k] + 1})


def test_conditional_error_components_use_paired_hours_at_each_site():
    from hybrid_wind.conditional_contrasts import station_errors

    y = np.array([[5.0, 4.0], [2.0, np.nan], [3.0, 7.0]])
    mid = np.array([[7.0, 2.0], [2.0, 3.0], [4.0, 7.0]])
    lo, hi = mid - 1, mid + 1
    result = station_errors(y, (mid, lo, hi, mid * 0))
    np.testing.assert_allclose(result["bias"], [1, -1])
    np.testing.assert_allclose(result["mse"], [5 / 3, 2])
    np.testing.assert_allclose(result["residual_var"], [2 / 3, 1])
    np.testing.assert_allclose(result["coverage"], [2 / 3, 0.5])
    np.testing.assert_allclose(result["above"], [0, 0.5])
    np.testing.assert_allclose(result["below"], [1 / 3, 0])
    with pytest.raises(ValueError):
        station_errors(y, (mid, hi, lo, mid * 0))


def test_conditional_network_effects_separate_cancellation_from_hourly_errors():
    from hybrid_wind.conditional_sparse import effects

    early = {k: (np.ones((2, 2)),) for k in ("gp", "blend", "conditional")}
    late = {k: (np.array([[0.0, 4.0], [2.0, 0.0]]),) for k in early}
    result = effects(early, late)
    np.testing.assert_array_equal(result.mae, 1.5)
    np.testing.assert_array_equal(result.mean_abs, 0.5)
    np.testing.assert_array_equal(result.over_01, 1)
    late["gp"][0][0, 0] = np.nan
    with pytest.raises(ValueError):
        effects(early, late)


def test_calibration_mask_is_applied_during_fitting_and_prediction(tmp_path, monkeypatch):
    from hybrid_wind import conditional_buffer as cb

    monkeypatch.chdir(tmp_path)
    plan = dict(context=["A", "B"], ids=["C"], buffered=[True, False])
    np.savez("plan.npz", **plan)
    monkeypatch.setattr(cb, "train", lambda d: d["residual"])
    for x in (np.nan, 0.0):
        np.savez("training.npz", **plan, model="m", plan=cb.PLAN, residual=[[1.0, x]])
        if np.isfinite(x):
            with pytest.raises(ValueError, match="local station"):
                cb.verify_fit("m", "plan.npz")
        else:
            assert cb.verify_fit("m", "plan.npz")[0, 0] == 1
    np.savez("plan.npz", **dict(plan, buffered=[False, True]))
    with pytest.raises(AssertionError):
        cb.verify_fit("m", "plan.npz")


def test_conditional_surface_controls_hold_direction_fixed():
    from hybrid_wind.conditional_grid_score import surface_controls

    a = np.ones((2, 3))
    d = dict(rea=5 * a, rea_u=3 * a, rea_v=-4 * a, blend=6 * a)
    b = {k + "_" + v: a for k in ("control", "trial") for v in ("speed", "u", "v")}
    b["conditional"] = 9 * a
    result = surface_controls(d, b, np.arange(2))
    for name, factor in [("blend", 6), ("target", 9), ("target_blend", 8)]:
        speed, u, v = result[name]
        np.testing.assert_allclose(speed, factor * a)
        np.testing.assert_allclose(np.hypot(u, v), speed)
        np.testing.assert_allclose(u, factor * 0.6)
        np.testing.assert_allclose(v, factor * -0.8)
    d["rea"][0, 0] = 4.0
    with pytest.raises(AssertionError):
        surface_controls(d, b, np.arange(2))


def test_conditional_domain_uses_interpolated_weights_and_inner_mask():
    from hybrid_wind.conditional import PRIOR, SHAPE
    from hybrid_wind.conditional_domain import summarize

    a = np.ones((2, 2))
    counts = np.zeros(SHAPE)
    counts[:, :, 4] = 3 * PRIOR
    tpi = np.array([[100.0, 50.0], [-100.0, 100.0]])
    mask = np.array([[True, True], [True, False]])
    before, after = (8 * a, 2 * a, 3 * a), (10 * a, 5 * a, 7 * a)
    rows = summarize(counts, a, a, tpi, a * 2, mask, before, after)
    np.testing.assert_allclose(rows[0], [3, 1.125, 2, 3, 6, 6, 0, 3, 15, 3])
    np.testing.assert_allclose(rows[:, 0], [3, 1, 1, 2, 0])
    np.testing.assert_allclose(rows[3, 1], 0.375)


def test_increment_alternatives_and_calm_limit():
    from hybrid_wind.increment_screen import targets

    background = np.array([2.0, 9.0, 40.0, 0.0])
    old = np.array([5.0, 4.0, 4.0, 5.0])
    center = np.full(4, 5.0)
    parent = np.array([1.0, 8.0, 40.0, 0.0])
    t = targets(background, old, center, parent, center - 2, center + 2)
    np.testing.assert_allclose(t["bounded"], [5, 4, 4, 5])
    np.testing.assert_allclose(t["winsor"], [5 + 1 / 3, 5 - 2 / 3, 0, 6])
    np.testing.assert_allclose(t["anomaly"], [19 / 3, 4, 0, 20 / 3])
    with pytest.raises(ValueError):
        targets(background, old, center, parent, center, center)


def test_hourly_increment_response_reconstructs_damped_endpoints():
    from hybrid_wind.increment_screen import response
    from hybrid_wind.stages import average, increment

    pair = np.array([[[2.0, 0.2], [0.0, -0.2]], [[0.0, 0.5], [-4.0, 0.1]]])
    z = np.array([[6.0, 8.0], [18.0, 22.0]])
    f = (10 - z[0]) / (z[1] - z[0])

    def mean(values):
        return average(values, np.zeros(2), np.ones(2))

    gp = np.array([2.5, 0.8])
    start = mean(pair)
    slope = response(start, mean(increment(pair, gp, f, z)), gp)
    for new in [np.array([0.0, 0.0]), np.array([3.0, 4.0])]:
        direct = mean(increment(pair, new, f, z))
        np.testing.assert_allclose(
            start + slope * (new - start[:, 0])[:, None], direct, atol=1.0e-12
        )
    with pytest.raises(ValueError):
        response(start, start, start[:, 0])


def test_bounded_trial_matches_screen_and_caps_nominal_change():
    from hybrid_wind.produce import bounded_target
    from hybrid_wind.increment_screen import targets

    rng = np.random.default_rng(3)
    base, old, center = rng.uniform(0, 30, (3, 10, 15))
    old = old.astype("f4")
    center = center.astype("f4")
    actual = bounded_target(base, old, center)
    expected = targets(base, old.astype(float), center.astype(float), base, base, base + 1)
    np.testing.assert_array_equal(actual, expected["bounded"])
    assert np.all(
        abs(0.25 * base + 0.75 * actual - center)
        <= abs(0.25 * base + 0.75 * old.astype(float) - center) + 1e-12
    )
    with pytest.raises(ValueError):
        bounded_target(base, old, -center)


def test_bounded_verification_rejects_bad_closure_and_changed_overlap():
    from hybrid_wind.bounded_score import REV, validate, check_overlap

    ids = np.array(["A", "B"])
    times = np.arange(24)
    v = np.ones((24, 2))
    b = dict(
        ids=ids,
        revision=REV,
        source_sha="sha",
        ending_utc=times,
        speed=2 * v,
        u=v,
        v=v,
        summary=np.ones((24, 3)) * 3,
        residual=np.zeros(24),
    )
    validate(b, ids, times, "sha")
    with pytest.raises(ValueError):
        validate(dict(b, residual=np.ones(24)), ids, times, "sha")
    with pytest.raises(ValueError):
        validate(dict(b, speed=v), ids, times, "sha")
    p = {k: (x[1:2] if k not in ("ids", "revision", "source_sha") else x) for k, x in b.items()}
    check_overlap(b, p)
    with pytest.raises(AssertionError):
        check_overlap(b, dict(p, u=p["u"] + 0.01))


@pytest.mark.parametrize("days,baseline", [(3, 2), (4, 3), (6, 4), (8, 6)])
def test_quarter_days_preserve_all_earlier_days(days, baseline):
    from hybrid_wind.year_samples import compare_quarter_prefix

    hours = np.arange(days * 96)
    data = dict(ending_utc=hours, ids=np.array(["A", "B"]), vector=np.ones((days * 96, 2, 3)))
    ix = hours % (days * 24) < baseline * 24
    old = {k: v if k == "ids" else v[ix] for k, v in data.items()}
    data["plan_sha"] = "a" * 64
    old["plan_sha"] = np.asarray(data["plan_sha"])
    compare_quarter_prefix(old, data, days)
    with pytest.raises(AssertionError):
        compare_quarter_prefix(old, dict(data, plan_sha="b" * 64), days)
    data["vector"][baseline * 24, 0, 1] = 2
    compare_quarter_prefix(old, data, days)
    data["vector"][days * 24, 0, 1] = 2
    with pytest.raises(AssertionError):
        compare_quarter_prefix(old, data, days)
    with pytest.raises(ValueError):
        compare_quarter_prefix(old, dict(data, extra=hours), days)


def test_strong_ranking_is_per_station_and_uses_no_observed_reporting_mask():
    from hybrid_wind.strong_ranking import forecasts, diagnostics, select_hours

    y = np.array([[np.nan, 2.0], [10.0, 1.0], [2.0, 8.0]])
    v = np.array([[11.0, 2.0], [8.0, 1.0], [2.0, 8.0]])
    p = np.array([[0.6, 0.0], [0.55, 0.0], [0.1, 0.1]])
    result = forecasts(v, p)
    np.testing.assert_array_equal(result["rank_probability"], [[1, 0], [0, 0], [0, 0]])
    score, _ = diagnostics(y, v, p, v, np.array([-80.0, 60.0]), ["A", "B"])
    a = score[score.group == "all"].set_index("method")
    assert a.loc["rank_probability", "hits"] == 0
    assert a.loc["known_count_probability", "hits"] == 1
    assert a.loc["above8", "events"] == 1
    np.testing.assert_array_equal(
        select_hours(np.ones_like(p), np.array([3, 1])), [[1, 1], [1, 0], [1, 0]]
    )
    with pytest.raises(ValueError):
        select_hours(v, np.array([-1, 0]))


def test_exposure_groups_preserve_the_entire_original_valley_sample():
    from hybrid_wind.valley_exposure import groups

    a = np.array([-55, -51, -50, -49, -60])
    elev = np.array([2000, 1999, 2100, 1800, 1900])
    masks = groups(a, elev, np.array([False, True, True, True, False]))
    np.testing.assert_array_equal(masks["upper"], [1, 0, 0, 0, 0])
    np.testing.assert_array_equal(masks["lower_ground"], [0, 1, 0, 0, 0])
    np.testing.assert_array_equal(masks["upper"] | masks["lower"], masks["valley"])
    assert not np.any(masks["upper"] & masks["lower"])
    with pytest.raises(ValueError):
        groups(a, elev * np.nan, masks["ground"])


def test_extra_calibration_never_includes_test_or_conditioning_stations():
    from hybrid_wind.additional_reports import extra_indices

    context = np.array(["A", "B", "C", "D"])
    mask = np.array([True, True, False, True])
    np.testing.assert_array_equal(extra_indices(context, ["Z"], ["B"], mask), [0, 3])
    for targets, network in [(["Z", "C"], ["B"]), (["Z"], ["Q"]), (["Z"], ["B", "B"])]:
        with pytest.raises(ValueError):
            extra_indices(context, targets, network, mask)


def test_enlarged_calibration_is_aligned_and_disjoint():
    from hybrid_wind.additional_score import combine

    a = np.ones((3, 1))
    fields = dict(mean=a, raw=a, residual=a, tpi=[10], ending=np.arange(3))
    d = dict(fields, context=["A"], ids=["B"])
    x = dict(fields, ids=["C"])
    result = combine(d, x)
    assert result["mean"].shape == (3, 2)
    for key in ["A", "B"]:
        with pytest.raises(ValueError):
            combine(d, dict(x, ids=[key]))
    with pytest.raises(AssertionError):
        combine(d, dict(x, ending=x["ending"] + 1))


def test_calibration_subset_is_ordered_by_input_ids_not_metadata_order():
    import pandas as pd
    from hybrid_wind.additional_score import standard

    meta = pd.DataFrame(
        dict(height_above_ground=[10, 6, 10], height_on_roof=[3, 0, 0]), index=["C", "A", "B"]
    )
    x = np.array([[1.0, 2.0, 3.0]])
    out = standard(dict(mean=x, raw=x, residual=x, tpi=x[0]), np.array(["A", "B", "C"]), meta)
    for k in ("mean", "raw", "residual", "tpi"):
        assert out[k].item() == 2


def test_calibration_guard_respects_all_exclusions_even_outside_scored_sites():
    from hybrid_wind.mast_transfer import guard

    guard(["A"], ["C"], ["D"], ["A", "B"])
    for extra in (["A"], ["B"], ["C"], ["D", "D"]):
        with pytest.raises(ValueError):
            guard(["A"], ["C"], extra, ["A", "B"])
    with pytest.raises(ValueError):
        guard(["A"], ["C"], ["D"], ["B"])


def test_projected_intervals_translate_asymmetry_before_lower_clipping():
    from hybrid_wind.projected_intervals import translate

    low, high, mean, speed = np.array([[1, 1], [6, 6], [3, 3], [0, 4]])
    a, b = translate(low, high, mean, speed)
    np.testing.assert_array_equal(a, [0, 2])
    np.testing.assert_array_equal(b, [3, 7])
    for wrong in [np.array([np.nan, 1]), np.array([0]), high + 1]:
        with pytest.raises(ValueError):
            translate(low, high, wrong, speed)


def test_envelope_extends_only_one_tail_and_never_excludes_the_wind():
    from hybrid_wind.projected_intervals import envelope

    low, high, mean, speed = np.array([[1, 1, 1], [6, 6, 6], [3, 3, 3], [0, 8, 3]])
    a, b = envelope(low, high, mean, speed)
    np.testing.assert_array_equal(a, [0, 1, 1])
    np.testing.assert_array_equal(b, [6, 11, 6])


def test_interval_day_split_uses_ending_midnight_once_and_checks_overlap(tmp_path):
    import json
    from hybrid_wind.projected_intervals import new_rows
    from hybrid_wind.year_samples import digest, key, DATES

    a, b = tmp_path / "one.json", tmp_path / "two.json"
    days = {key(d): ["a" * 64, "b" * 64] for d in DATES[:2]}
    for path, data in [(a, {key(DATES[0]): days[key(DATES[0])]}), (b, days)]:
        path.write_text(json.dumps(data))
        path.with_suffix(".json.ready").write_text(digest(path))
    ends = np.datetime64("2019-01-01T01") + np.arange(48)
    np.testing.assert_array_equal(new_rows(ends, b, a), np.arange(48) >= 24)
    with pytest.raises(ValueError, match="incomplete"):
        new_rows(ends[:-1], b, a)
    days[key(DATES[0])][0] = "c" * 64
    b.write_text(json.dumps(days))
    b.with_suffix(".json.ready").write_text(digest(b))
    with pytest.raises(ValueError, match="unchanged"):
        new_rows(ends, b, a)


def test_envelope_quantization_is_outward_and_rim_is_masked():
    from hybrid_wind.envelope import FILL, STEP, pack_bounds

    support = np.array([[1, 1, 0.9]])
    speed = np.array([[0, 5.555, 2]])
    lo, hi = np.maximum(0, speed - 1.001), speed + 5.003
    a, b = pack_bounds(lo, hi, speed, support)
    assert a[0, 2] == b[0, 2] == FILL
    for error in (lo - a * STEP, b * STEP - hi):
        assert np.all((error[:, :2] >= 0) & (error[:, :2] <= STEP))
    for bad in (hi + np.nan, speed - 0.1, hi + 400):
        with pytest.raises(ValueError):
            pack_bounds(lo, bad, speed, support)


def test_envelope_reopens_and_requires_consistent_source_and_bounds(tmp_path):
    import netCDF4 as nc
    from hybrid_wind.envelope import store

    path = tmp_path / "bounds.nc"
    h = np.array([1])
    a = np.ones((1, 2, 3))
    result = dict(lower=a, conditional=3 * a, upper=5 * a)
    with nc.Dataset(tmp_path / "grid.nc", "w") as f:
        f.epsg = 2056
        for k, n in [("time", 2), ("bounds", 2), ("x", 3), ("y", 2)]:
            f.createDimension(k, n)
        for k in ("x", "y"):
            f.createVariable(k, "f8", k)[:] = np.arange(len(f.dimensions[k]))
        t = f.createVariable("time", "i4", "time")
        t.units = "hours since 2005-01-01 00:00:00 UTC"
        t.calendar = "proleptic_gregorian"
        t[:] = [1, 2]
        f.createVariable("time_bounds", "i4", ("time", "bounds"))[:] = [[0, 1], [1, 2]]
        for k in ("context_count", "lag_fill"):
            f.createVariable(k, "i4", "time")[:] = [1, 0]
        f.createVariable("station_support", "f4", ("y", "x"))[:] = [[1, 1, 0.9], [0, 1, 1]]
        f.createVariable("speed", "f4", ("time", "y", "x"))[:] = 4
        created, hashes, peak, sha = store(path, f, h, "source", result)
        assert created and len(hashes) == 1 and not peak.any()
        with nc.Dataset(path) as g:
            assert g["speed_lower"][0, 0, 0] == 1
            assert g["speed_upper"][0, 0, 0] == 6
            assert g["speed_lower"][0, 0, 2] is np.ma.masked
        marker = path.with_suffix(".nc.ready")
        marker.unlink()
        retry = store(path, f, h, "source", result)
        assert not retry[0] and marker.read_text().strip() == sha == retry[-1]
        with pytest.raises(ValueError, match="metadata"):
            store(path, f, h, "changed", result)
        with pytest.raises(ValueError, match="rounding"):
            store(path, f, h, "source", dict(result, upper=8 * a))
        marker.write_text("bad")
        with pytest.raises(ValueError, match="damaged"):
            store(path, f, h, "source", result)


def test_envelope_transfer_excludes_development_quarter():
    from datetime import datetime
    from hybrid_wind.joint import calibration
    from hybrid_wind.envelope import EXPANDED, ANNUAL

    for i in range(12):
        assert calibration(datetime(2020, i + 1, 1)) == (EXPANDED, f"q{i // 3 + 1}")
    assert calibration(datetime(2005, 1, 1)) == (ANNUAL, "expanded")


def test_joint_maps_require_matching_calibration_calendar_and_posterior(tmp_path, monkeypatch):
    from hybrid_wind import joint
    from hybrid_wind.checkpoint import store
    from hybrid_wind.produce import digest

    table = tmp_path / "table.npz"
    np.savez(table, expanded=np.full(4, 1.0))
    table.with_suffix(".npz.ready").touch()
    sha = digest(table)
    monkeypatch.setattr(joint, "calibration", lambda start: (sha, "expanded"))
    hours = np.datetime64("2019-01-01T01") + np.arange(24)
    identity = ["weather", "stations", "model", "grid", "sx", "sources", "observed"]
    key = joint.table_key(hours, table, identity)
    assert key[:7] == identity and key[-2:] == [sha, "expanded"]
    with pytest.raises(AssertionError):
        joint.table_key(hours + 1, table, identity)
    with pytest.raises(ValueError):
        joint.table_key(hours[:10], table, identity)
    data = dict(
        ending_utc=hours,
        inputs=identity[:4],
        exposure_sha256=identity[4],
        sources_sha256=identity[5],
        policy=identity[6],
    )
    path = tmp_path / "posterior.npz"
    speeds = np.full((24, 2, 3), 3.0, dtype="f4")
    np.savez(path, speed=speeds, **data)
    maps = tmp_path / "maps"
    for i in range(2):
        v = speeds[i]
        store(maps, hours[i], key, np.stack([v, v + 1, v - 1, v + 2]))
    recovered = joint.recover(maps, path, table, np.arange(2))
    np.testing.assert_array_equal(recovered["speed"], speeds[:2])
    np.testing.assert_array_equal(recovered["conditional"], speeds[:2] + 1)
    with pytest.raises(ValueError, match="missing"):
        joint.recover(maps, path, table, np.arange(3))
    np.savez(path, speed=speeds + 1, **data)
    with pytest.raises(AssertionError):
        joint.recover(maps, path, table, np.arange(2))
    table.write_bytes(b"wrong")
    with pytest.raises(ValueError, match="calibration"):
        joint.table_key(hours, table, identity)


def test_joint_blocks_reject_negative_unordered_or_incomplete_maps():
    from hybrid_wind.joint import checked

    for bad in ([1, 2, 3, 4], [2, 3, 1, 2], [-1, 2, 1, 3], [1, 2, 0, np.nan], [1, 2]):
        with pytest.raises(ValueError):
            checked(np.array(bad).reshape(-1, 1, 1))


def test_joint_overlap_checks_all_packed_grids_and_dates():
    import json
    from hybrid_wind.envelope_score import overlap, JOINT, REV

    sig = dict(product="p", receipt="r", posterior="gp", table="q", fit="a", hicar="h", grid="g")
    series = {
        k: np.arange(24)
        for k in (
            "hashes",
            "ending_utc",
            "hybrid",
            "conditional",
            "speed",
            "lower",
            "upper",
            "counts",
            "lag",
        )
    }
    joined = dict(
        series,
        ids=["A"],
        bounds=np.ones((2, 24)),
        signature=json.dumps(dict(sig, revision=JOINT, mode="joint")),
    )
    original = dict(joined, signature=json.dumps(dict(sig, revision=REV)))
    overlap(joined, original)
    with pytest.raises(AssertionError):
        overlap(joined, dict(original, hashes=np.arange(24) + 1))
    with pytest.raises(ValueError):
        overlap(joined, dict(original, signature=json.dumps(dict(sig, revision=REV, grid="x"))))
    with pytest.raises(ValueError):
        overlap(joined, dict(original, ending_utc=np.repeat(0, 24)))


def test_archive_recomputes_raw_envelope_hashes_and_checks_wind(tmp_path):
    import netCDF4 as nc
    from hybrid_wind.envelope import store
    from hybrid_wind.envelope_archive import audit

    path, wind = tmp_path / "bounds.nc", tmp_path / "wind.nc"
    a = np.ones((24, 2, 3))
    hours = np.arange(24)
    stats = dict(lower=a * 1.0003, conditional=a * 3, upper=a * 4.001)
    with nc.Dataset(wind, "w") as f:
        f.epsg = 2056
        for k, n in [("time", 24), ("bounds", 2), ("x", 3), ("y", 2)]:
            f.createDimension(k, n)
        for k in ("x", "y"):
            f.createVariable(k, "f8", k)[:] = np.arange(len(f.dimensions[k]))
        t = f.createVariable("time", "i4", "time")
        t.units = "hours since 2005-01-01 00:00:00 UTC"
        t.calendar = "proleptic_gregorian"
        t[:] = hours + 1
        f.createVariable("time_bounds", "i4", ("time", "bounds"))[:] = np.c_[hours, hours + 1]
        for k in ("context_count", "lag_fill"):
            f.createVariable(k, "i4", "time")[:] = hours
        f.createVariable("station_support", "f4", ("y", "x"))[:] = [[1, 1, 0.9], [0, 1, 1]]
        f.createVariable("speed", "f4", ("time", "y", "x"))[:] = hours[:, None, None] * a
        _, hashes, _, sha = store(path, f, hours, "{}", stats)
    receipt = audit(path, wind, {})
    assert receipt["sha256"] == sha
    np.testing.assert_array_equal(receipt["hashes"], hashes)
    from hybrid_wind.year_samples import StationBounds

    indices = (np.array([1, 0, 1]), np.array([1, 0, 2]))
    sample = {"ids": np.array(["A", "B", "C"]), "ending_utc": hours + 1}
    captured = StationBounds(indices, sample)
    assert audit(path, wind, {}, capture=captured) == receipt
    assert captured.sha == sha
    from hybrid_wind.envelope import NAMES

    with nc.Dataset(path) as f:
        expected = np.stack([f[name][:][:, indices[0], indices[1]] for name in NAMES])
    np.testing.assert_array_equal(np.stack(captured.hours, axis=1), expected)
    from hybrid_wind.joint_product import publish

    target = tmp_path / "archive/envelope.nc"
    for attempt in ("first", "retry"):
        work = tmp_path / attempt
        work.mkdir()
        record = publish(wind, target, {}, stats, work)
        assert record == audit(target, wind, {})
        assert record["hashes"] == receipt["hashes"]
    with pytest.raises(ValueError, match="metadata"):
        audit(path, wind, {"different": True})
    with nc.Dataset(wind, "r+") as f:
        f["speed"][23, 0, 0] = 50
    with pytest.raises(ValueError, match="outside"):
        audit(path, wind, {})
    with nc.Dataset(wind, "r+") as f:
        f["station_support"][0, 0] = 0.99
    with pytest.raises(ValueError, match="mask"):
        audit(path, wind, {})


def test_joint_predict_finishes_after_fresh_hour_with_weather_lag(tmp_path, monkeypatch):
    """Exercise daily serialization after calibration and checkpoint recovery."""
    from types import SimpleNamespace
    import sys
    from hybrid_wind import conditional, exposure, history, joint
    from hybrid_wind.produce import digest

    x, y = np.arange(1480), np.arange(32)
    chunks = dict(
        x=x, y=y, azimuth=np.arange(0, 360, 5), SX_RADIUS500=np.zeros((72, 32, 1480), "i1")
    )
    module = SimpleNamespace(B=tmp_path, chunk=lambda root, key: chunks[key])
    monkeypatch.setitem(sys.modules, "analysis.wind2020.extract", module)
    monkeypatch.setattr(exposure, "select", lambda table, az: table[0])
    monkeypatch.setattr(history, "sector", lambda a: np.zeros((24, 1 + 265 * 370), "i1"))
    gp = SimpleNamespace(
        names=["NWP_SX_500M_10M", "NWP_WSPEED_10M_AV", "TOPO_TPI_2000M"],
        condition=lambda *args: None,
        predict=lambda state, mat: (mat[:, 1], np.zeros(len(mat)), np.ones(len(mat))),
        moments=lambda mu, sd: (np.ones_like(mu),),
        a=2.0,
        b=1.0,
        c=1.0,
    )
    monkeypatch.setattr(history, "Frozen", lambda path: gp)
    monkeypatch.setattr(conditional, "correct", lambda table, mean, rea, tpi, mu, sd: (mu, sd))
    weather, stations, model, grid, table = [
        tmp_path / (name + ".npz") for name in ("weather", "sites", "gp", "grid", "fit")
    ]
    ends = np.datetime64("2005-01-01T01") + np.arange(24)
    lag = np.arange(24) == 0
    np.savez(
        weather,
        ids=["A"],
        ending_utc=ends,
        lag_fill=lag,
        NWP_WSPEED_10M_AV=np.ones((24, 1 + 265 * 370), "f4"),
    )
    np.savez(
        stations,
        ids=["A"],
        excluded=["B"],
        ending_utc=ends,
        y=np.ones((24, 1)),
        sx=np.zeros((1, 72)),
        TOPO_TPI_2000M=[0],
    )
    np.savez(grid, x=x, y=y, TOPO_TPI_2000M=np.zeros((32, 1480)))
    np.savez(table, expanded=np.ones(1))
    table.with_suffix(".npz.ready").touch()
    monkeypatch.setattr(joint, "calibration", lambda date: (digest(table), "expanded"))
    model.touch()
    (tmp_path / "sources").write_text("fixture")
    first = tmp_path / "first"
    first.mkdir()
    monkeypatch.chdir(first)
    monkeypatch.delenv("CYCLE_RESTART_DIR", raising=False)
    monkeypatch.setenv("STOP_AFTER_GP", "1")
    history.predict(weather, stations, model, grid, joint_table=table)
    assert not (first / "posterior.npz").exists()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CYCLE_RESTART_DIR", str(first))
    monkeypatch.delenv("STOP_AFTER_GP")
    history.predict(weather, stations, model, grid, joint_table=table)
    with np.load("posterior.npz") as p:
        np.testing.assert_array_equal(p["lag_fill"], lag)
        np.testing.assert_array_equal(p["ending_utc"], ends)
        np.testing.assert_array_equal(p["speed"], 1)


def test_window_joint_resume_and_driver_identity(tmp_path):
    import json
    import subprocess
    from datetime import datetime
    from hybrid_wind.joint_cycle import check, identity
    from hybrid_wind.produce import digest
    from hybrid_wind.window_plan import commands

    rev = "a" * 40
    driver = tmp_path / ("hybrid-" + rev[:7])
    driver.mkdir()
    manifest = driver / "window.sha256"
    manifest.write_text("driver")
    sha = digest(manifest)
    row = ("2019-04-04T00", "b" * 64, "118,119")
    setup = rev, sha, "A,B", [row]
    for mode, jobs in (("weather", []), ("interrupt", []), ("resume", [23]), ("solve", [24])):
        code = commands(*setup, mode, jobs, joint=True)
        subprocess.run(["bash", "-n"], input=code, text=True, check=True)
        assert "JOINT_INFERENCE=1" in code
        assert "submit_wind_stage " + mode in code
        if mode == "resume":
            assert "export CYCLE_JOB=23" in code
            assert "submit_wind_stage solve" not in code
    for mode, jobs in (("bounds", [24]), ("audit", [])):
        script = commands(*setup, mode, jobs, joint=True)
        assert script.endswith("submit_wind_stage " + mode)
        assert "submit_wind_stage solve" not in script
        if mode == "audit":
            assert ".npz.ready" not in script and "export CYCLE_JOB" not in script
        with pytest.raises(ValueError):
            commands(*setup, mode, jobs)
    with pytest.raises(ValueError):
        commands(*setup, "resume", [23])
    day = datetime.fromisoformat(row[0])
    spec = identity(day, driver, rev, sha)
    record = tmp_path / "inference.json"
    record.write_text(json.dumps(spec))
    record.with_suffix(".json.ready").write_text(digest(record))
    check(tmp_path, spec)
    with pytest.raises(ValueError):
        check(tmp_path, dict(spec, fit="q2"))
    record.write_text("{}")
    with pytest.raises(ValueError):
        check(tmp_path, {})
    manifest.write_text("changed")
    with pytest.raises(ValueError):
        identity(day, driver, rev, sha)


def test_joint_site_reconstruction_rejects_transposed_or_inward_bounds():
    from hybrid_wind.joint_check import endpoints

    m = np.array([[2.0, 3.0]])
    speed = np.array([[0.2, 4.5]])
    saved = np.array([[[0.0, 2.0]], [[3.0, 5.5]]])
    exact, err = endpoints(saved, m - 1, m + 1, m, speed)
    np.testing.assert_array_equal(exact, saved)
    assert np.all(err == 0)
    with pytest.raises(ValueError):
        endpoints(saved.T, m - 1, m + 1, m, speed)
    saved[1, 0, 0] -= 0.001
    with pytest.raises(ValueError):
        endpoints(saved, m - 1, m + 1, m, speed)


def test_empirical_quantiles_exclude_held_out_hours_and_retain_prior():
    from hybrid_wind.empirical_limits import histogram, limits, SHAPE

    x = np.array([[1.0, 1.0, 1.0], [2.0, 2.0, 2.0]])
    y = np.array([[0.0, 0.6, np.nan], [1.0, 2.0, 3.0]])
    data = dict(mean=np.where(np.isfinite(y), x, np.nan), raw=x, residual=y, tpi=np.zeros(3))
    train = np.array([True, False])
    h = histogram(data, train)
    assert h.sum() == 2
    assert h.sum(1).reshape(SHAPE)[2, 6, 3] == 2
    data["residual"][1] -= 10
    np.testing.assert_array_equal(histogram(data, train), h)
    q = limits(h)
    np.testing.assert_allclose(q[:, 0, 0, 0], [-1.64485, 1.64485], atol=0.0002)
    assert (q[0] < q[1]).all()
    assert (limits(1000 * h)[:, 2, 6, 3] > -0.01).all()
    with pytest.raises(ValueError):
        histogram(data, ~np.ones(2, bool))
    with pytest.raises(ValueError):
        limits(-h)


def test_altitude_pools_unrepresented_sites_and_excludes_test_hours():
    from hybrid_wind.altitude import apply, fit, upper_weight
    from hybrid_wind.conditional import learn

    w = np.array([1000.0, 2000.0, 3000.0])
    np.testing.assert_array_equal(upper_weight(w), [0, 0.5, 1])
    x = np.ones((2, 3))
    z = np.array([[-1.0, 0, 1.0], [3.0, 3, 3.0]])
    d = dict(mean=x, raw=x, tpi=np.zeros(3), residual=z)
    mask = np.array([True, False])
    base = learn(d, mask)
    a = fit(d, mask, w, base)
    z[1] *= -1
    np.testing.assert_array_equal(a, fit(d, mask, w, base))
    low = fit(d, mask, w * 0, base)
    np.testing.assert_array_equal(low[:2, 1], base[:2])
    mu, sd = apply(a, w, x, x, d["tpi"], 0 * x, x)
    assert (sd > 0).all() and (mu[:, 0] < 0).all() and (mu[:, 2] > 0).all()
    with pytest.raises(AssertionError):
        fit(d, ~mask, w, base)


def test_interval_inventory_requires_complete_bound_days(tmp_path, monkeypatch):
    from hybrid_wind import joint_inventory as j

    dates = [j.START + j.timedelta(days=i) for i in range(3)]
    a, b, c = dates
    monkeypatch.setattr(j, "binding", lambda p, d: {"cycle": "cycle-45"})
    checked = []
    monkeypatch.setattr(j, "retain", lambda root, archive, day: checked.append(day))
    monkeypatch.setattr(j, "process", lambda root, archive, day, *pins: checked.append((day, pins)))

    def folder(day, version):
        path = tmp_path / version / j.HISTORY / day.strftime("%Y/%m/%Y%m%dT00")
        path.mkdir(parents=True)
        for ext in ("nc", "nc.ready", "json", "lock"):
            (path / ("envelope." + ext)).touch()
        return path

    def verify():
        return j.reconcile_limits(tmp_path, j.HISTORY, set(dates))

    folder(a, "envelope_8979f58")
    with pytest.raises(ValueError, match="2005-01-02 needs replay from cycle-45"):
        verify()
    folder(b, "envelope_8979f58")
    with pytest.raises(ValueError, match="2005-01-03 needs bounds from cycle-45"):
        verify()
    p = folder(c, "envelope_window_v1")
    assert verify() == set(dates)
    assert checked == [a, b, (c, (j.DRIVER, j.MANIFEST, j.DRIVER))]
    (p / "envelope.nc.ready").unlink()
    with pytest.raises(ValueError, match="partial"):
        verify()
    (p / "envelope.nc.ready").touch()
    extra = p / ".transfer-incomplete"
    extra.touch()
    with pytest.raises(ValueError, match="unexpected"):
        verify()
    extra.unlink()
    extra.symlink_to(p / "envelope.nc")
    with pytest.raises(ValueError, match="link"):
        verify()
    extra.unlink()
    with pytest.raises(ValueError, match="unexpected"):
        j.reconcile_limits(tmp_path, j.HISTORY, {a, b})
    folder(a, "envelope_window_v1")
    with pytest.raises(ValueError, match="unexpected"):
        verify()


def test_interval_inventory_verification_scope_and_transition(tmp_path, monkeypatch, capsys):
    from datetime import datetime
    from hybrid_wind import joint_inventory as j

    legacy = datetime(2019, 1, 2)
    transition = datetime(2019, 4, 4)
    current = datetime(2019, 4, 5)
    assert len(j.OPTIONAL) == 18
    monkeypatch.setattr(j, "binding", lambda p, d: {"cycle": "cycle-5"})
    calls = []
    monkeypatch.setattr(j, "process", lambda root, arc, d, *pins: calls.append((d, pins)))
    for day in [transition, datetime(2020, 2, 11)]:
        folder = tmp_path / "envelope_window_v1" / j.VERIFY / day.strftime("%Y/%m/%Y%m%dT00")
        folder.mkdir(parents=True)
        for ext in ("nc", "nc.ready", "json"):
            (folder / ("envelope." + ext)).touch()
    assert j.reconcile_limits(tmp_path, j.VERIFY, {legacy, transition}) == {transition}
    assert calls == [(transition, (*j.TRANSITION, j.DRIVER))]
    assert "earlier wind-only verification days 1" in capsys.readouterr().out
    with pytest.raises(ValueError, match="2019-04-05 needs bounds"):
        j.reconcile_limits(tmp_path, j.VERIFY, {legacy, transition, current})
    with pytest.raises(ValueError, match="wrong verification year"):
        j.reconcile_limits(tmp_path, j.VERIFY, {datetime(2020, 2, 11)})
    with pytest.raises(ValueError, match="2019-01-01 needs replay"):
        j.reconcile_limits(tmp_path, j.VERIFY, {datetime(2019, 1, 1), transition})


def test_cpu_trial_changes_only_the_duration_and_short_target():
    from hybrid_wind.cpu_check import inputs

    base = dict(hours=24, lag_fill=[0] * 24, context_count=[37] * 24, inputs=list(range(30)))
    inputs(base, base, 24)
    small = dict(hours=1, lag_fill=[0], context_count=[37], inputs=[0, 1, 2, 99, 27, 28, 29])
    inputs(base, small, 1)
    for i in (0, 1, 2, 4, 5, 6):
        wrong = small["inputs"].copy()
        wrong[i] = -1
        with pytest.raises(ValueError):
            inputs(base, dict(small, inputs=wrong), 1)
    with pytest.raises(ValueError):
        inputs(base, dict(small, context_count=[36]), 1)
    with pytest.raises(ValueError):
        inputs(base, dict(base, inputs=[0] * 30), 24)


def test_closing_day_requires_final_endpoint_and_exact_hour():
    from hybrid_wind.archive_edges import closing_inputs

    day = dict(
        hours=24,
        first_hour=175297,
        lag_fill=[0] * 24,
        context_count=list(range(91, 115)),
        inputs=list(range(30)),
        kind="historical_mlwind",
        forcing="direct",
    )
    hour = dict(
        day,
        hours=1,
        first_hour=175320,
        lag_fill=[0],
        context_count=[114],
        inputs=[0, 24, 25, 999, 27, 28, 29],
    )
    closing_inputs(day, hour)
    for change in (
        dict(first_hour=175319),
        dict(context_count=[113]),
        dict(lag_fill=[1]),
        dict(inputs=[0, 23, 24, 999, 27, 28, 29]),
    ):
        with pytest.raises(ValueError):
            closing_inputs(day, dict(hour, **change))


def test_network_grid_retains_only_simultaneous_reports_and_2020_values():
    from hybrid_wind.network_grid import intersect

    ending = np.arange("2005-01-01T01", "2021-01-01T01", dtype="datetime64[h]")
    ids = np.arange(13)
    active = np.ones((len(ending), len(ids)), bool)
    # First 2005 July interval and final interval of 30 June, which also ends in July.
    row = np.searchsorted(ending, np.datetime64("2005-07-01T01"))
    active[row - 1, 0] = False
    active[row, 1] = False
    ends = np.arange("2020-07-01T00", "2020-07-01T02", dtype="datetime64[h]")
    active[np.searchsorted(ending, ends), 2] = False
    y = np.arange(26, dtype=float).reshape(2, 13)
    y[:, 2] = np.nan
    station = dict(ending_utc=ends, ids=ids, y=y)
    mask = dict(ending=ending, context=ids, active=active)
    trial, count = intersect(mask, station, ends)
    np.testing.assert_array_equal(count, [11, 11])
    assert np.isnan(trial[0, 0]) and np.isnan(trial[1, 1])
    assert np.isnan(trial[:, 2]).all() and y[1, 1] == 14
    np.testing.assert_array_equal(trial[:, 3:], y[:, 3:])
    with pytest.raises(AssertionError):
        intersect(mask, dict(station, ids=ids[::-1]), ends)
    with pytest.raises(AssertionError):
        intersect(mask, dict(station, y=np.zeros_like(y)), ends)


def test_network_grid_signs_and_exclusions():
    from hybrid_wind.network_grid import statistics

    dense = dict(speed=np.array([9, 7, 2, 99]), u=np.zeros(4), v=np.zeros(4))
    sparse = dict(speed=np.array([8, 10, 2, 0]), u=np.ones(4), v=np.zeros(4))
    total = statistics(dense, sparse, np.ones(4), np.arange(4) < 3, np.array([80, -90, 0, 90]))
    np.testing.assert_array_equal(total[0], [3, 3, 2, 4, 3, 1, 1, 1])
    np.testing.assert_array_equal(total[1], total[3])
    assert total[2, 2] == 3


def test_reporting_trial_requires_unchanged_pilot():
    from hybrid_wind.network_grid_score import check_pilot

    day = dict(
        ids=np.arange(48),
        control=np.array("f"),
        counts=np.arange(24),
        totals=np.ones((24, 4, 8)),
        mean_abs_quantiles=np.ones(4),
    )
    pilot = dict(
        day, totals=np.ones((1, 4, 8)), counts=np.array([1]), mean_abs_quantiles=np.zeros(4)
    )
    check_pilot(day, pilot)
    with pytest.raises(AssertionError):
        check_pilot(day, dict(pilot, counts=np.array([2])))
    day["totals"][1, 0, 0] += 1
    with pytest.raises(AssertionError):
        check_pilot(day, pilot)


def test_shared_window_keeps_frozen_inference_and_changes_only_solve(tmp_path):
    import subprocess
    from hybrid_wind.joint_inventory import DRIVER, MANIFEST
    from hybrid_wind.window_plan import commands

    rows = [("2005-01-04T00", "a" * 64, "21"), ("2005-01-05T00", "a" * 64, "21")]
    args = ("c" * 40, "f" * 64, "NONE", rows, "run", [])
    for kwargs in [
        dict(shared=True),
        dict(joint=True),
        dict(joint=True, shared=True, solver_cpus=1),
    ]:
        with pytest.raises(ValueError):
            commands(*args, **dict({"solver_cpus": 2}, **kwargs))

    driver = tmp_path / "icon_hicar" / ("hybrid-" + DRIVER[:7])
    driver.mkdir(parents=True)
    for n in (2, 8):
        script = commands(*args, shared=True, joint=True, solver_cpus=n)
        assert f"WINDOW_REV={DRIVER}" in script and f"WINDOW_SHA={MANIFEST}" in script
        assert script.count("--dependency=afterok:") == 5
        assert script.count(f"--cpus-per-task={n}") == 2
        assert ("SOLVE_REV=" in script) == (n == 2)
        # Exercise actual stage and launcher selection with a local replacement for sbatch.
        script = "\n".join(
            x
            for x in script.splitlines()
            if not x.startswith(("test ", "module ", "[ ! -f", "    bash scripts/"))
        )
        stub = """
sbatch() { echo "$STAGE ${!#}" >&2; echo 123; }
"""
        run = subprocess.run(
            ["bash", "-c", stub + script],
            env={"SCRATCH": str(tmp_path)},
            text=True,
            check=True,
            capture_output=True,
        )
        base = str(driver / "hybrid_wind/window.sbatch")
        solve = base.replace(DRIVER[:7], "c" * 7) if n == 2 else base
        assert (
            run.stderr.splitlines() == [f"weather {base}", f"solve {solve}", f"finish {base}"] * 2
        )


def test_quarter_contrasts_keep_midnight_pairs_and_equal_station_weights():
    from hybrid_wind.quarter_scores import contrasts, windows, paired

    ends = np.concatenate(
        [np.datetime64(f"2019-{month:02d}-08T01") + np.arange(24) for month in (1, 4, 7, 10)]
    )
    bad = ends.copy()
    bad[-24:] += np.timedelta64(1, "D")
    with pytest.raises(ValueError, match="unbalanced"):
        windows(bad)
    with pytest.raises(ValueError, match="complete days"):
        windows(ends - np.timedelta64(1, "h"))
    one = np.ones((96, 3))
    obs = one.copy()
    obs[1:24, 0] = np.nan
    v = np.zeros_like(one)
    measured = np.stack([3 * obs, 3 * obs, v], axis=-1)
    measured[0, 2, 0] = 2
    data = dict(
        ending_utc=ends,
        e=np.array([0.0, 1.0, 1.0e5]),
        n=np.zeros(3),
        obs=obs,
        measured=measured,
        hybrid=one + [3, 0, 0],
        blend=one,
        point_blend=one,
        mlwind=one,
        gp=3 * one,
        hybrid_u=v,
        hybrid_v=3 * one,
        rea_u=3 * one,
        rea_v=v,
    )
    result = contrasts(data)
    runs = contrasts(data, irregular=True)
    day = runs[runs.period == "2019-01-08_2019-01-08"].query('control=="blend"').set_index("metric")
    assert day.loc["degrees_1", "pairs"] == 49
    assert day.loc["degrees_2.5", "pairs"] == 48
    omitted = runs[runs.period == "without_2019-01-08_2019-01-08"]
    assert (omitted["pairs"] == 3 * 72).all()
    q = result[(result.period == "Q1") & (result.control == "blend")].set_index("metric")
    assert q.loc["speed", "pairs"] == 49
    assert q.loc["speed", "mae_change"] == 1
    assert q.loc["speed", "blocks"] == 2
    assert q.loc["degrees_2.5", "pairs"] == 48
    assert q.loc["degrees_2.5", "mae_change"] == pytest.approx(90)
    assert q.loc["vector", "mae_change"] == pytest.approx(np.sqrt(18))
    with pytest.raises(ValueError, match="invalid loss"):
        paired(data["e"], data["n"], np.isfinite(one), obs, one)


def test_monthly_restart_uses_utc_calendar_and_bounds_the_gaps(tmp_path, monkeypatch):
    from hybrid_wind import archive_month as m, reconcile as r

    assert len(m.days("2024-02")) == 29
    assert len(m.days("2019-02")) == 28
    for month in ("2019-1", "2004-12", "2025-01", "2020-13"):
        with pytest.raises(ValueError):
            m.days(month)
    rows = list(range(7305))
    monkeypatch.setattr(r, "calendar", lambda path: rows)
    assert r.status(tmp_path, None, None, None, None, month="2024-12") == rows[-31:]
    assert r.status(tmp_path, None, None, None, None, month="2005-01") == rows[:31]
    (tmp_path / "2024").symlink_to(tmp_path)
    with pytest.raises(ValueError, match="monthly archive"):
        m.scope(tmp_path, "2024-01")


def test_monthly_restart_checks_incoming_and_outgoing_joins(tmp_path, monkeypatch):
    from hybrid_wind import archive_month as m

    dates = m.days("2019-04")
    first, last = dates[0], dates[-1]
    assert m.joins(tmp_path, "2019-04", set(dates)) == 0
    with pytest.raises(ValueError, match="outside"):
        m.joins(tmp_path, "2019-04", {last + m.DAY})
    calls = []
    monkeypatch.setattr(m, "inspect", lambda path: path.name)
    monkeypatch.setattr(m, "common", lambda a, b, day: calls.append((a, b, day)))

    def read(path, day):
        return dict(opening=day, closing=day + m.DAY)

    monkeypatch.setattr(m, "read", read)
    for d in [first - m.DAY, last + m.DAY]:
        path = m.product(tmp_path, d)
        path.parent.mkdir(parents=True)
        path.touch()
        with pytest.raises(ValueError, match="partial"):
            m.joins(tmp_path, "2019-04", {first, last})
        for ext in (".nc.ready", ".json", ".edges.json", ".edges.json.ready"):
            path.with_suffix(ext).touch()
    calls.clear()
    assert m.joins(tmp_path, "2019-04", {first, last}) == 2
    assert [i[-1] for i in calls] == [first, last + m.DAY]
    assert m.joins(tmp_path, "2019-04", {first + m.DAY, last - m.DAY}) == 0
    monkeypatch.setattr(m, "read", lambda path, day: dict(opening=day, closing=day))
    with pytest.raises(ValueError, match="midnight"):
        m.joins(tmp_path, "2019-04", {last})


def test_monthly_layout_ignores_other_months_only(tmp_path):
    from hybrid_wind import joint_inventory as j, restart_check as r

    (tmp_path / "2005/02").mkdir(parents=True)
    (tmp_path / "2005/02/partial").touch()
    assert j.layout(tmp_path, set(), month="2005-01") == set()
    assert r.check_layout(tmp_path, set(), month="2005-01") == 0
    for month in ["2005-02", None]:
        with pytest.raises(ValueError, match="unexpected"):
            j.layout(tmp_path, set(), month=month)
        with pytest.raises(ValueError, match="unexpected"):
            r.check_layout(tmp_path, set(), month=month)
    with pytest.raises(ValueError, match="wrong interval"):
        j.layout(tmp_path, {j.START}, month="2005-02")


def test_site_table_does_not_fill_missing_hours_or_extrapolate_hybrid():
    from hybrid_wind.quarter_scores import by_site

    ends = np.arange("2019-01-01T01", "2020-01-01T01", dtype="datetime64[h]")
    ix = np.isin(
        (ends - np.timedelta64(1, "h")).astype("datetime64[D]"),
        np.array(["2019-01-01", "2019-04-01", "2019-07-01", "2019-10-01"], dtype="datetime64[D]"),
    )
    one = np.ones((len(ends), 2))
    y = one.copy()
    y[ix] = 2
    good = np.ones_like(y, dtype=bool)
    good[ix, 1] = False
    good[:744, 1] = False
    full = dict(ending_utc=ends, ids=["A", "B"], obs=y, mlwind=one, station_rea=one * 5)
    d = dict(
        ending_utc=ends[ix],
        ids=full["ids"],
        tpi=np.zeros(2),
        obs=np.where(good[ix], y[ix], np.nan),
        mlwind=one[ix],
        point_blend=2 * one[ix],
        blend=one[ix],
        hybrid=one[ix] * 3,
    )
    table = by_site(d, full, good)
    assert table.sample_obs_mean[0] == 2 and table.year_obs_mean[0] == pytest.approx(1 + 96 / 8760)
    assert table.sample_hybrid_mae[0] == 1 and np.isnan(table.sample_hybrid_mae[1])
    assert table.monthly90.tolist() == [True, False]
    assert not any(k.startswith("year_hybrid") for k in table)
    with pytest.raises(AssertionError):
        by_site(dict(d, mlwind=one[ix] + 1), full, good)


def test_station_bounds_are_complete_bound_and_sealed(tmp_path):
    import json
    from hybrid_wind.daily import sealed
    from hybrid_wind.envelope import STEP, FILL
    from hybrid_wind.year_samples import StationBounds, inventory

    with pytest.raises(ValueError, match="require --joint"):
        inventory(None, None, station_bounds=True)
    sample = dict(ids=np.array(["A", "B"]), ending_utc=np.arange(24))
    a = StationBounds((np.array([1, 0]), np.array([2, 1])), sample)
    dest = tmp_path / "bounds"
    sig = json.dumps(dict(product="a" * 64))
    raw = np.arange(12, dtype="u2").reshape(2, 2, 3)
    with pytest.raises(ValueError, match="unexpected interval"):
        a(1, raw, sig, "b" * 64)
    with pytest.raises(ValueError, match="missing station"):
        a(0, np.full_like(raw, FILL), sig, "b" * 64)
    a(0, raw, sig, "b" * 64)
    with pytest.raises(ValueError, match="different interval"):
        a(1, raw, sig, "c" * 64)
    with pytest.raises(ValueError, match="incomplete"):
        a.write(dest, "d" * 64, "a" * 64)
    assert not dest.exists()
    for i in range(1, 24):
        a(i, raw + i, sig, "b" * 64)
    with pytest.raises(ValueError, match="unbound"):
        a.write(dest, "d" * 64, "c" * 64)
    a.write(dest, "d" * 64, "a" * 64)
    with np.load(sealed(dest, "bounds")) as check:
        assert check["envelope"] == "b" * 64 and check["sample"] == "d" * 64
        np.testing.assert_array_equal(check["bounds"][:, 3], np.array([[8, 4], [14, 10]]) * STEP)
    with pytest.raises(FileExistsError):
        a.write(dest, "d" * 64, "a" * 64)


def test_verified_extension_checks_old_digests_and_orders_new_days(tmp_path):
    import json
    from hybrid_wind.year_samples import DATES, key, digest, added

    def selection(name, indices, sha):
        f = tmp_path / (name + ".json")
        f.write_text(json.dumps({key(DATES[i]): [sha * 64, "b" * 64] for i in indices}))
        f.with_suffix(".json.ready").write_text(digest(f))
        return f

    prior = selection("old", [3, 0], "a")
    curr = selection("new", [1, 3, 2, 0], "a")
    assert [d for d, _, _ in added(curr, prior)] == [DATES[1], DATES[2]]
    for bad in [prior, selection("loss", [0, 2, 4], "a"), selection("changed", [0, 2, 3], "c")]:
        with pytest.raises(ValueError, match="extension"):
            added(bad, prior)


def test_interval_analysis_bins_use_predicted_speed_and_close_at_eight():
    from hybrid_wind.joint_check import groups

    predicted = np.array([[0.0, 1.0, 2.5, 8.0, 8.01]])
    observed = predicted[:, ::-1]
    masks = dict(groups(observed, predicted, np.zeros(5)))
    bins = np.stack([v for k, v in masks.items() if k.startswith("analysis_")])
    np.testing.assert_array_equal(bins.sum(0), np.ones_like(observed))
    np.testing.assert_array_equal(bins.argmax(0), [[0, 1, 2, 2, 3]])
    np.testing.assert_array_equal(masks["strong"], [[True, False, False, False, False]])


def test_storage_probe_bounds_and_roundtrip(tmp_path, monkeypatch):
    from hybrid_wind.storage_probe import pack, compress

    monkeypatch.chdir(tmp_path)
    x = np.array([[[1.009, -0.019, 3.205], [1.0001, -0.234, 0]]], dtype="<f4")
    q = pack(x)
    assert abs(q.astype(float) * 0.01 - x).max() <= 0.0050001
    assert compress(x) > 0 and compress(q) > 0
    assert not list(tmp_path.iterdir())
    for bad in [327.67, -328.0, np.nan]:
        with pytest.raises(ValueError):
            pack(np.array([bad]))


def test_packed_wind_keeps_vector_inside_speed_and_bounds():
    from hybrid_wind.storage_probe import pack_vector, STEP

    rng = np.random.default_rng(183)
    u, v = rng.normal(0, 7, (2, 10000)).astype("f4")
    u[:4] = [0.0, 0.0026, 0.0049, 0.0]
    v[:4] = [0.0, 0.0026, 0.0025, 0.001]
    s = np.hypot(u, v)
    s[50:100] += 1.0
    a, b, c = pack_vector(s, u, v)
    assert np.all(np.hypot(b.astype(float), c.astype(float)) <= a)
    assert np.max(abs(a * STEP - s)) <= STEP / 2 + 1e-12
    for q, y in [(b, u), (c, v)]:
        assert np.max(abs(q * STEP - y)) <= 1.5 * STEP + 2e-5
    for bad in [s * 0, s + 170, s * np.nan]:
        with pytest.raises(ValueError):
            pack_vector(bad, u, v)


def test_episode_windows_never_connect_gaps_or_wrap_the_year():
    from hybrid_wind.quarter_scores import episodes

    starts = np.array(
        ["2019-01-01", "2019-03-31", "2019-04-01", "2019-12-31"], dtype="datetime64[D]"
    )
    ends = (starts[:, None] + np.arange(1, 25).astype("timedelta64[h]")).ravel()
    out = dict(episodes(ends))
    assert len(out) == 7
    np.testing.assert_array_equal(ends[out["2019-03-31_2019-04-01"]], ends[24:72])
    assert out["without_2019-12-31_2019-12-31"].sum() == 72
    for bad in [ends[::-1], ends[:-1], ends + 1, ends[:72], np.tile(ends, 2)]:
        with pytest.raises(ValueError):
            episodes(bad)
