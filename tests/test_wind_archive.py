import hashlib
import json
from pathlib import Path
import subprocess
import sys

import netCDF4
import numpy as np
import pytest

from scripts.run_national_campaign_evaluation import validate_segment, parse_time


SCRIPTS = Path(__file__).resolve().parents[1] / "case_studies/swiss_200m/validation"
sys.path.insert(0, str(SCRIPTS))
from archive_wind_climatology_output import (  # noqa: E402
    DIAGNOSTICS, HORIZONTAL, VARIABLES, grid_digest,
)
sys.path.remove(str(SCRIPTS))


def create_case(root):
    attempt = root / "attempt-1"
    outputs = attempt / "output"
    outputs.mkdir(parents=True)
    keep = np.array([[1, 0, 1], [0, 1, 1]], dtype=np.int8)
    lat = np.arange(6, dtype="f4").reshape(2, 3) * 0.01 + 46
    lon = lat - 38
    source = outputs / "wind.nc"
    with netCDF4.Dataset(source, "w") as raw:
        for name, length in zip((*HORIZONTAL, "time", "height_agl"), (2, 3, 7, 7)):
            raw.createDimension(name, length)
        time = raw.createVariable("time", "f8", ("time",))
        time.units = "hours since 2020-01-14 00:00:00"
        time[:] = np.arange(7) + 0.432 / 3600
        raw.createVariable("lat", "f4", HORIZONTAL)[:] = lat
        raw.createVariable("lon", "f4", HORIZONTAL)[:] = lon
        raw.createVariable("height_agl", "f4", ("height_agl",))[:] = [50, 75, 100, 125, 150, 200, 250]
        for name in (*VARIABLES, *DIAGNOSTICS):
            dimensions = ("time", "height_agl", *HORIZONTAL) if "_agl_" in name else ("time", *HORIZONTAL)
            variable = raw.createVariable(name, "f4", dimensions)
            variable[1:] = 4.126 if name.startswith("u") else 2.124
            if name in DIAGNOSTICS:
                variable[0] = 1.25
    mask = root / "mask.nc"
    with netCDF4.Dataset(mask, "w") as dataset:
        for dim, length in zip(HORIZONTAL, keep.shape):
            dataset.createDimension(dim, length)
        dataset.createVariable("archive_mask", "i1", HORIZONTAL)[:] = keep
        dataset.grid_sha256 = grid_digest(lat, lon)
        dataset.boundary_source = "synthetic"
        dataset.buffer_m = 5000
    static = root / "static.nc"
    (attempt / "segment.json").write_text(json.dumps({
        "status": "complete", "output_profile": "wind_climatology", "output_files": 1,
        "output_times": 7, "start": "2020-01-14T00:00:00", "end": "2020-01-14T06:00:00",
        "static": str(static), "restart": str(root / "restart.nc"),
    }))
    return attempt, source, mask, keep, static


def run_archive(attempt, destination, mask, *options):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "archive_wind_climatology_output.py"),
         str(attempt), str(destination), "--mask", str(mask), *options],
        capture_output=True, text=True,
    )


@pytest.mark.parametrize("step", ["0.01", "0"])
def test_archive_precision_mask_and_evaluator_fallback(tmp_path, step):
    attempt, source, mask, keep, static = create_case(tmp_path)
    destination = attempt / "archive"
    result = run_archive(attempt, destination, mask, "--wind-step-ms", step)
    assert result.returncode == 0, result.stderr
    assert (destination / "archive.ready").is_file()
    with netCDF4.Dataset(destination / source.name) as dataset:
        assert len(dataset.dimensions["time"]) == 7
        assert len(dataset.dimensions["diagnostic_time"]) == 2
        wind = dataset["u10m_mean_1h"]
        assert wind.dtype == ("i2" if step == "0.01" else "f4")
        assert np.ma.getmaskarray(wind[0]).all()
        np.testing.assert_array_equal(np.ma.getmaskarray(wind[1]), ~keep.astype(bool))
        assert float(wind[1, 0, 0]) == pytest.approx(4.13 if step == "0.01" else 4.126)
        assert dataset["psfc"][0, 0, 0] == 1.25
    (destination / "archive.ready").unlink()
    assert run_archive(attempt, destination, mask, "--wind-step-ms", step).returncode == 0
    assert (destination / "archive.ready").is_file()
    source.unlink()
    result = validate_segment(
        attempt, parse_time("2020-01-14T00:00:00"), parse_time("2020-01-14T06:00:00"),
        static, require_restart=False,
    )
    assert result["outputs"] == [destination / source.name]


def test_archive_rejects_other_grids_without_publishing(tmp_path):
    attempt, _, mask, _, _ = create_case(tmp_path)
    with netCDF4.Dataset(mask, "a") as dataset:
        dataset.grid_sha256 = hashlib.sha256(b"different grid").hexdigest()
    destination = attempt / "archive"
    result = run_archive(attempt, destination, mask)
    assert result.returncode != 0
    assert "grid coordinates do not match" in result.stderr
    assert not destination.exists()
