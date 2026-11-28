from datetime import datetime
import json

import netCDF4
import numpy as np
import pytest

from orchestration.archive_restart_checkpoint import compare_netcdf, publish_checkpoint
from orchestration.monthly_checkpoints import monthly_segments


def test_monthly_segments_follow_utc_calendar():
    start = datetime(2019, 12, 31, 12)
    end = datetime(2020, 3, 1)
    rows = list(monthly_segments(start, end, 12))
    assert [cut for _, _, cut in rows] == [
        datetime(2020, 1, 1), datetime(2020, 2, 1), datetime(2020, 3, 1),
    ]
    for index, segment_start, cut in rows:
        assert (segment_start - start).total_seconds() == 12 * 3600 * index
        assert (cut - segment_start).total_seconds() == 12 * 3600
    with pytest.raises(ValueError, match="misses the calendar-month checkpoint"):
        list(monthly_segments(start, end, 7))
    # A shortened final segment can land on a month boundary.
    assert list(monthly_segments(datetime(2020, 2, 29, 18), end, 12)) == [
        (0, datetime(2020, 2, 29, 18), end),
    ]


def test_restart_archive_checks_every_variable_and_recovers_ready(tmp_path, monkeypatch):
    attempt = tmp_path / "attempt-1"
    restart = attempt / "restart" / "restart.nc"
    restart.parent.mkdir(parents=True)
    with netCDF4.Dataset(restart, "w") as data:
        data.title = "restart"
        data.createDimension("time", None)
        data.createDimension("x", 2)
        data.createVariable("state", "f8", ("time", "x"), fill_value=-1)[0] = [0.0, -0.0]
        data.createVariable("clock", "i8", ())[:] = 1
    (attempt / "segment.json").write_text(json.dumps({
        "status": "complete", "restart": str(restart), "end": "2020-03-01T00:00:00",
    }))

    def copy_dataset(command, *, check):
        assert check and command[3:6] == ["-s", "-d", "1"]
        with netCDF4.Dataset(command[-2]) as source, netCDF4.Dataset(command[-1], "w") as target:
            target.setncatts(source.__dict__)
            target.createDimension("time", None)
            target.createDimension("x", 2)
            target.createVariable("state", "f8", ("time", "x"), fill_value=-1, zlib=True)[0] = source["state"][0]
            target.createVariable("clock", "i8", ())[:] = source["clock"][:]

    monkeypatch.setattr("orchestration.archive_restart_checkpoint.shutil.which", lambda _: "nccopy")
    monkeypatch.setattr("orchestration.archive_restart_checkpoint.subprocess.run", copy_dataset)
    destination = tmp_path / "archive"
    report = publish_checkpoint(attempt, destination, 1)
    assert report["verified_variables"] == 2
    ready = destination / "checkpoint.ready"
    ready.unlink()
    assert publish_checkpoint(attempt, destination, 1) == report
    assert ready.is_file()
    with netCDF4.Dataset(destination / restart.name, "a") as copy:
        copy["state"][0, 1] = np.float64(0)
    with pytest.raises(ValueError, match="values differ"):
        compare_netcdf(restart, destination / restart.name)
