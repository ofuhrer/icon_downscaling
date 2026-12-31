"""Small controls for replay-only interpolation and one-step prefetch."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import subprocess

import numpy as np
import pytest

from hybrid_wind.direct import interpolate
from hybrid_wind.stream_probe import columns, prefetch


def test_ordered_stream():
    calls = []

    def load(p, d):
        calls.append((p, d))
        if d == 2:
            raise OSError("failed read")
        return d

    with ThreadPoolExecutor(1) as pool:
        get = prefetch(load, ["a", "b", "c"], [0, 1, 2], pool)
        assert get("a", 0) == 0
        with pytest.raises(ValueError, match="order"):
            get("c", 2)
        assert get("b", 1) == 1
        with pytest.raises(OSError, match="failed read"):
            get("c", 2)
    assert calls == [("a", 0), ("b", 1), ("c", 2)]


def test_vertical_probe(tmp_path):
    compiler = shutil.which("g++-16") or shutil.which("g++")
    if not compiler:
        pytest.skip("requires C++ compiler")
    src = Path(__file__).resolve().parents[1] / "hybrid_wind/remap_probe.cu"
    lib = tmp_path / "remap.so"
    subprocess.run(
        [
            compiler,
            "-std=c++17",
            "-O3",
            "-ffp-contract=off",
            "-x",
            "c++",
            "-shared",
            "-fPIC",
            str(src),
            "-o",
            str(lib),
        ],
        check=True,
    )
    f = columns(lib)
    rng = np.random.default_rng(25)
    g = rng.uniform(10, 20, (81, 8, 10)).cumsum(axis=0)
    t = rng.uniform(3, 17, (28, 8, 10)).cumsum(axis=0) + rng.uniform(-20, 100, (8, 10))
    for wind in [True, False]:
        v = rng.normal(size=g[int(wind) :].shape)
        np.testing.assert_array_equal(f(g, v, t, wind), interpolate(g, v, t, wind))
        with pytest.raises(RuntimeError):
            f(g, v, t + 2000, wind)
        with pytest.raises(ValueError):
            f(g, v[:-1], t, wind)


def test_checkpoint_handoff(tmp_path):
    from datetime import datetime, timedelta
    from types import SimpleNamespace
    from hybrid_wind.checkpoint import store, checkpoint
    from hybrid_wind.stream_day import HourlyTargets, wait_for

    stop = SimpleNamespace(poll=lambda: 0)
    dates = [datetime(2019, 1, 8) + timedelta(hours=i) for i in range(3)]
    targets = HourlyTargets(tmp_path, dates, stop, (2, 3))
    with pytest.raises(RuntimeError):
        wait_for(tmp_path / "missing", stop)
    key = ["id"] * 6 + ["observed", "joint-v1", "cal", "expanded"]
    data = np.ones((4, 2, 3), dtype=np.float32)
    data[3] += 1
    for when in targets.ends:
        store(tmp_path / "maps", when, key, data)
    with pytest.raises(ValueError, match="order"):
        targets[1]
    np.testing.assert_array_equal(targets[0], data[0])
    np.testing.assert_array_equal(targets[1], data[0])
    path = tmp_path / "target.npz"
    np.savez(path, ending_utc=targets.ends, speed_m_s=data[:2])
    targets.verify(path)
    np.savez(path, ending_utc=targets.ends, speed_m_s=data[:2] + 1)
    with pytest.raises(AssertionError):
        targets.verify(path)
    path = checkpoint(tmp_path / "maps", targets.ends[0])
    path.write_bytes(b"bad")
    with pytest.raises(ValueError, match="checksum"):
        HourlyTargets(tmp_path, dates, stop, (2, 3))[0]


def test_prefix_requires_all_endpoints():
    from hybrid_wind.stream_day import check_prefix

    meta = {"inputs": ["domain", "zero", "one", "two", "three", "target"], "hours": 3}
    check_prefix(meta, ["zero", "one", "two"], 2)
    for bad in (["zero", "one"], ["zero", "one", "wrong"], ["one", "two", "three"]):
        with pytest.raises(ValueError, match="wrong endpoints"):
            check_prefix(meta, bad, 2)


def test_pilot_separate_from_reference():
    from hybrid_wind.stream_day import pilot_layout

    for mode in ("cpu", "gpu"):
        pilot_layout(None, mode, "pipeline", 24)
        pilot_layout(Path("reference.nc"), mode, "pipeline", 2)
        with pytest.raises(ValueError):
            pilot_layout(None, mode, "pipeline", 2)
    pilot_layout(Path("reference.nc"), "gpu-balance", "pipeline", 2, directional=True)
    for n in (1, 3, 23):
        with pytest.raises(ValueError):
            pilot_layout(Path("reference.nc"), "gpu-balance", "pipeline", n, directional=True)
    with pytest.raises(ValueError):
        pilot_layout(None, "gpu-balance", "pipeline", 2, directional=True)
    pilot_layout(None, "cpu", "serial", 24)
    pilot_layout(Path("reference.nc"), "gpu-balance", "pipeline", 24)
    with pytest.raises(ValueError):
        pilot_layout(None, "gpu-balance", "pipeline", 24)
    with pytest.raises(ValueError):
        pilot_layout(Path("reference.nc"), "gpu-balance", "pipeline", 2)
    with pytest.raises(ValueError):
        pilot_layout(Path("reference.nc"), "cpu", "serial", 24)
    with pytest.raises(ValueError):
        pilot_layout(None, "gpu", "serial", 24)


def test_blind_station_comparison(tmp_path):
    from hybrid_wind.stream_compare import same_samples

    a = tmp_path / "serial.npz"
    b = tmp_path / "stream.npz"
    common = dict(speed=[1.0, np.nan], posterior_sha="same")
    np.savez(a, product_sha="serial", **common)
    np.savez(b, product_sha="pipeline", **common)
    same_samples(a, b)
    np.savez(b, product_sha="pipeline", **dict(common, speed=[1.0, 0.0]))
    with pytest.raises(AssertionError):
        same_samples(a, b)
    np.savez(b, product_sha="pipeline", **dict(common, posterior_sha="changed"))
    with pytest.raises(AssertionError):
        same_samples(a, b)
    np.savez(b, **common)
    with pytest.raises(ValueError):
        same_samples(a, b)


def test_device_wind_tolerances():
    from hybrid_wind.device_balance import compare_field

    a = np.array([1.0, 0.0], dtype="f4")
    b = np.nextafter(a, np.float32(2.0))
    assert compare_field("speed", a, b) == (2, float(b[0] - a[0]))
    with pytest.raises(AssertionError):
        compare_field("x", a, b)
    with pytest.raises(ArithmeticError):
        compare_field("u", a, a + 1.0e-4)
    with pytest.raises(ValueError):
        compare_field("v", a, a * np.nan)
    with pytest.raises(ValueError):
        compare_field("v", a, np.ma.array(b, mask=[True, False]))
    with pytest.raises(ArithmeticError):
        compare_field("max_flux_error", a, a)
    compare_field("max_flux_error", a * 1e-14, a * 1e-13)


def test_directional_pair_stream_and_reconciliation(tmp_path):
    from hybrid_wind.corridor_stream import MapPair
    from hybrid_wind.checkpoint import store
    from hybrid_wind.produce import calculate
    from types import SimpleNamespace

    shape = (2, 3)
    times = np.arange("2019-01-08T00", "2019-01-08T03", dtype="datetime64[h]")
    key = ["weather", "revision"]
    reader = MapPair(tmp_path, times, None, shape, key)
    grid = np.ones(shape, dtype="f4")
    data = np.array([2 * grid, 3 * grid, grid, 4 * grid, 5 * grid])
    for when in reader.ends:
        store(tmp_path, when, key, data)
    with pytest.raises(ValueError, match="order"):
        reader[1]
    dom = SimpleNamespace(
        load=lambda i, t: SimpleNamespace(u=i, v=0),
        mesh=SimpleNamespace(at10=lambda state: (grid, 0 * grid)),
        hour=lambda left, right, v, w, increments: dict(speed=v, max_flux_error=0),
    )
    rows = list(
        calculate(
            dom, range(3), times.astype("datetime64[s]").tolist(), (reader, reader.centers), grid
        )
    )
    for _, out in rows:
        np.testing.assert_array_equal(out["speed"], 5 * grid)
    path = tmp_path / "target.npz"

    def bind(idx):
        np.savez(
            path,
            ending_utc=reader.ends,
            recipe=key,
            speed_m_s=np.stack([data[0]] * 2),
            conditional=np.stack([data[idx]] * 2),
        )

    bind(4)
    reader.verify(path)
    bind(1)
    with pytest.raises(AssertionError):
        reader.verify(path)
    bind(4)
    reader.folder = tmp_path / "changed"
    data[3] += 1
    store(reader.folder, reader.ends[0], key, data)
    with pytest.raises(ValueError, match="changed"):
        reader.verify(path)
    with pytest.raises(ValueError, match="identity"):
        MapPair(reader.folder, times, None, shape, ["wrong"])[0]


def test_directional_pair_receipts_reject_mixed_products(tmp_path):
    import json
    from datetime import datetime
    from hybrid_wind.corridor_stream_audit import (
        receipt,
        EVIDENCE,
        MODEL,
        STATIC,
        HICAR,
        SOURCE,
        identity,
        calibration,
    )
    from hybrid_wind.produce import digest
    from hybrid_wind.publish import transfer

    day = "2019-01-08"
    start = datetime.fromisoformat(day)
    revision, manifest = "a" * 40, "b" * 64
    folder = tmp_path / "durable"
    src = [
        "cycle",
        "stations",
        MODEL,
        STATIC,
        "sx",
        "sources",
        "observed",
        "joint-v1",
        *calibration(start),
    ]
    wind, limits = tmp_path / "20190108T00-24h.nc", tmp_path / "limits.nc"
    wind.write_bytes(b"wind")
    limits.write_bytes(b"limits")
    record = dict(
        day=start.isoformat(),
        coordinator=revision,
        hicar=HICAR,
        manifest=manifest,
        reference=EVIDENCE[day],
        preparation=SOURCE,
        recipe=identity(src, revision, compact=True),
        wind=digest(wind),
        limits=digest(limits),
    )
    for path, key in [(wind, "wind"), (limits, "limits")]:
        transfer(path, folder, dict(record, filename=path.name, sha256=record[key]))
    pair = folder / "pair.json"
    pair.write_text(json.dumps(record))
    with pytest.raises(FileNotFoundError):
        receipt(folder, day, revision, manifest)
    pair.with_suffix(".json.ready").write_text(digest(pair))
    assert receipt(folder, day, revision, manifest)[0] == record
    with pytest.raises(ValueError, match="receipt"):
        receipt(folder, "2019-01-09", revision, manifest)
    (folder / "limits.json").write_text((folder / "20190108T00-24h.json").read_text())
    with pytest.raises(ValueError, match="disconnected"):
        receipt(folder, day, revision, manifest)


def test_directional_trial_derives_key_only_after_the_live_inputs_close(tmp_path, monkeypatch):
    from datetime import datetime
    import hybrid_wind.corridor_stream as stream
    from hybrid_wind.produce import digest
    from hybrid_wind.replay import save

    revision = "a" * 40
    monkeypatch.setenv("STREAM_REV", revision)
    monkeypatch.setenv("STATIONS_SHA", "1" * 64)
    cycle = tmp_path / "new"
    trial = stream.Trial(tmp_path, datetime(2019, 1, 10), cycle)
    assert trial.original is None and not cycle.exists()
    receiver, centers = trial.pair([trial.start], None, (1, 1))
    assert not centers and callable(receiver.key)
    cycle.mkdir()
    times = np.datetime64("2019-01-10T00") + np.arange(1, 25).astype("timedelta64[h]")
    weather = cycle / "cycle.npz"
    save(weather, ending_utc=times)
    (cycle / "cycle.sha256").write_text(digest(weather) + "  cycle.npz\n")
    station, model, grid = [tmp_path / k for k in ("station", "model", "grid")]
    for p in (station, model, grid):
        p.write_bytes(p.name.encode())
    monkeypatch.setenv("STATIONS_SHA", digest(station))
    trial.inputs = [weather, station, model, grid]
    src = cycle / "sources"
    src.write_text(
        "\n".join(
            [stream.SOURCE, stream.HICAR, "2019-01-10T00", "24", digest(station), stream.MODEL]
        )
    )
    with pytest.raises(ValueError, match="static data"):
        receiver.key()
    src.write_text("another source")
    with pytest.raises(ValueError, match="configuration"):
        receiver.key()


def test_directional_join_only_allows_driver_change():
    from hybrid_wind.corridor_stream_sites import PAIR, NEW, join

    a = dict(
        first_hour=193, inputs=list(range(30)), hours=24, kind="bounded_trial", forcing="direct"
    )
    b = dict(a, first_hour=217, inputs=list(range(30)))
    b["inputs"][1] = a["inputs"][25]
    left = ((a, (PAIR[0], "same_grid")), {"closing": "same"})
    right = ((b, (NEW[0], "same_grid")), {"opening": "same"})
    join(left, right)
    with pytest.raises(ValueError, match="midnight"):
        join(left, ((b, (NEW[0], "different_grid")), right[1]))
    with pytest.raises(ValueError, match="predictors"):
        join(left, (right[0], {"opening": "other"}))
    b["inputs"][1] = 0
    with pytest.raises(ValueError, match="midnight"):
        join(left, right)


def test_stream_scores_keep_missing_and_upper_misses_separate():
    from hybrid_wind.corridor_stream_score import scores

    speed = np.full((2, 4), 5.0)
    obs = speed.copy()
    obs[1, 1] = np.nan
    obs[1, 0] = 10
    vel = np.stack([speed, speed, 0 * speed], -1)
    measured = vel.copy()
    measured[1, 1] = np.nan
    measured[1, 0] = [10, 10, 0]
    d = dict(
        ids=np.array(list("abcd")),
        tpi=np.array([-100, 100, 0, 0]),
        e=np.arange(4) * 1e5,
        n=np.zeros(4),
        obs=obs,
        measured=measured,
        mlwind=speed,
        point_blend=speed,
        ground=np.ones(4, bool),
    )
    s = dict(
        wind=vel.transpose(0, 2, 1),
        raw=speed,
        u=speed,
        v=0 * speed,
        gp=speed,
        targets=np.stack([speed, speed], 1),
        limits=np.stack([speed - 1, speed + 1]),
    )
    out = scores(d, s, "synthetic")
    row = out["scores"].query("method=='trial' and group=='all'").iloc[0]
    assert row.n == 7 and row.miss == 1 and row.mae == pytest.approx(5 / 8)
    val = out["limits"].query("group=='strong_valley'").iloc[0]
    assert val["count"] == 1 and val.high == 1 and val.coverage == 0
    s["limits"][1, 0, 0] = 4
    with pytest.raises(ValueError, match="interval"):
        scores(d, s, "synthetic")


def test_trace_bounded_update_uses_endpoint_speeds():
    from hybrid_wind.corridor_stages import trace
    from hybrid_wind.stages import average

    pair = np.array([[[3.0, 0.0], [4.0, 0.0]], [[-6.0, 0.0], [-8.0, 0.0]]])
    targets = np.array([[1.0, 4.0], [3.0, 6.0]])
    initial, target, updated = trace(
        pair,
        targets,
        np.zeros(2),
        np.array([[10.0, 10.0], [25.0, 25.0]]),
        lambda uv: average(uv, np.zeros(2), np.full(2, 0.99)),
        np.full(2, 0.99),
    )
    np.testing.assert_allclose(initial[:, 0] * 0.99, [7.5, 0])
    np.testing.assert_allclose(target, [1.5, 6.0])
    np.testing.assert_allclose(updated[1], 0)
    s = np.array([5.0, 10.0])
    expected = s * (1 - 0.75 * 0.8 * s / np.hypot(s, 0.5))
    assert updated[0, 0] * 0.99 == pytest.approx(expected.mean())
    assert np.hypot(*updated[0, 1:]) * 0.99 == pytest.approx(np.diff(expected)[0] / 2)


def test_protect_background_only_when_both_support_it():
    from hybrid_wind.corridor_stage_score import retain

    target = np.array([1.0, 2.0, 5.0, 8.0, 1.0, 3.0])
    base = np.array([4.0, 10.0, 12.0, 4.0, 8.0, 8.0])
    raw = np.array([15.0, 6.0, 9.0, 12.0, 1.0, 8.0])
    np.testing.assert_array_equal(retain(target, base, raw), [1.0, 3.0, 7.0, 8.0, 1.0, 5.5])
    np.testing.assert_array_equal(retain(target, raw, base), retain(target, base, raw))
    with pytest.raises(ValueError, match="invalid wind"):
        retain(target, base, np.full(6, np.nan))


def test_screen_distinguishes_lost_hits_and_removed_false_alarms():
    from hybrid_wind.corridor_stage_score import analyze

    obs = np.array([[9.0, 5.0, np.nan], [8.0, 10.0, np.nan]])
    data = dict(ids=np.array(["X", "Y", "Z"]), tpi=np.array([52.0, -56.0, 0.0]), obs=obs)
    parent = np.full(obs.shape, 10.0)
    gp = np.full(obs.shape, 4.0)
    final = np.array([[9.0, 3.0, 10.0], [1.0, 9.0, 10.0]])
    rows, changes = analyze("test", data, parent, gp, gp, parent, gp * 0 + 0.75, final, np.ones(3))
    allrows = {r["stage"]: r for r in rows if r["group"] == "all"}
    assert allrows["projected"]["hits"] == 2
    assert allrows["adjusted"]["hits"] == 0
    assert changes[0]["hits_lost"] == changes[0]["false_removed"] == 2
    assert changes[1]["hits_added"] == 2 and changes[1]["false_added"] == 0
    assert all(r["group"] != "Z" for r in rows)


def test_coupled_comparison_only_allows_driver_and_target_change():
    from hybrid_wind.coupled_audit import same_inputs

    old = dict(coordinator="old", inputs=list(range(30)), context_count=[20])
    new = dict(old, coordinator="new", inputs=old["inputs"].copy())
    new["inputs"][26] = "other"
    ref = ((old, ("old", "hicar", "grid", "method")), ["edge"])
    trial = ((new, ("new", "hicar", "grid", "method")), ["edge"])
    same_inputs(ref, trial)
    with pytest.raises(ValueError):
        same_inputs(ref, (trial[0], ["other"]))
    for index in [0, 1, 25, 27, 28, 29]:
        new["inputs"][index] = "wrong"
        with pytest.raises(ValueError):
            same_inputs(ref, trial)
        new["inputs"][index] = index
    new["context_count"] = [19]
    with pytest.raises(ValueError):
        same_inputs(ref, trial)


def test_paired_reader_accepts_original_receipt_with_external_packing_hash(tmp_path, monkeypatch):
    from hybrid_wind import coupled_audit as audit

    day = "2019-01-09"
    old = dict(recipe=["inputs", audit.PAIR[0]])
    new = dict(recipe=["inputs", "trial"], packed=audit.PACKED[day])
    verified = []

    def check(folder, *args, **kwargs):
        verified.append(folder.name)
        return ((dict(coordinator="rev", inputs=list(range(30))), ("rev", "same")), [])

    def receipt(folder, day, revision, manifest):
        return (new if revision == "trial" else old, folder, None)

    monkeypatch.setattr(audit, "check", check)
    monkeypatch.setattr(audit, "receipt", receipt)
    monkeypatch.setattr(audit, "compare", lambda *args, **kwargs: None)
    audit.day_check(tmp_path, day, 999, "trial", "manifest", device=True)
    assert verified == ["job-6036230", "job-999"]
    new["packed"] = "wrong"
    with pytest.raises(ValueError, match="packed"):
        audit.day_check(tmp_path, day, 999, "trial", "manifest", device=True)
