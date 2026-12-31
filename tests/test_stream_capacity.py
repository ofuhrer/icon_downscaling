import pytest

from hybrid_wind.stream_capacity import allocation, profile


def test_four_way_overlap_counts_slowest_finish_and_charges_each_job():
    rows = [
        f"{i}|normal-shared|COMPLETED|0:0|nid0|2026-12-31T13:00:0{i}|2026-12-31T13:00:1{i}|10|billing=8,node=1,gres/gpu=1,cpu=8"
        for i in range(4)
    ]
    assert allocation(rows)[1:] == (7, 13, 40)
    for old, new in [
        ("nid0", "nid1"),
        ("COMPLETED", "FAILED"),
        ("gpu=1", "gpu=2"),
        ("13:00:0", "13:01:0"),
        ("13:00:1", "13:01:1"),
    ]:
        with pytest.raises(ValueError):
            allocation(rows[:3] + [rows[3].replace(old, new)])
    with pytest.raises(ValueError, match="no common"):
        allocation(rows[:3] + [rows[3].replace("13:00", "13:01")])


def test_profile_excludes_startup_and_counts_device_work_once():
    lines = []
    for i in range(1, 25):
        times = dict(encode=3, device_distribution=1, moments=0.25, predict_inclusive=4)
        lines.extend(
            [f"time GP mean max seconds 2 8 {100 if i == 1 else 7}", f"GP substeps {i} {times}"]
        )
    assert profile(lines) == (7, 3, 1.25)
    with pytest.raises(ValueError):
        profile(lines[:-1])


def test_repeated_packed_codes_and_signed_zero(tmp_path):
    import netCDF4 as nc
    from hybrid_wind.coupled_audit import identical_arrays

    files = (tmp_path / "a.nc", tmp_path / "b.nc")
    for i, p in enumerate(files):
        with nc.Dataset(p, "w") as f:
            f.version = str(i)
            f.createDimension("time", 2)
            f.createVariable("code", "u2", ("time",))[:] = [0, 65535]
            f.createVariable("wind", "f4").assignValue(0.0)
    identical_arrays(*files)
    with nc.Dataset(files[1], "r+") as f:
        f["wind"].assignValue(-0.0)
    with pytest.raises(ValueError, match="raw data wind"):
        identical_arrays(*files)


def test_cpu_placement_and_hourly_order():
    from hybrid_wind.season_capacity import series

    rows = [
        f"{i}|pp-long|COMPLETED|0:0|nid{i}|2026-12-31T13:00:00|2026-12-31T13:00:10|10|billing=8,node=1,cpu=8"
        for i in range(4)
    ]
    assert allocation(rows, gpu=False, hosts=4)[1:] == (10, 10, 40)
    with pytest.raises(ValueError):
        allocation(rows, gpu=False, hosts=1)
    with pytest.raises(ValueError):
        allocation(rows, hosts=4)
    lines = ["map a 1.25", "b 4", "map b 2.75"]
    assert series(lines, "map ", ["a", "b"]) == [1.25, 2.75]
    with pytest.raises(ValueError):
        series(lines, "map ", ["b", "a"])
