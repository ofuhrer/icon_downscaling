import json
from pathlib import Path
from datetime import datetime, timedelta
import subprocess
import sys

import netCDF4
import numpy as np
import pytest

from case_studies.swiss_200m.validation.compare_hicar_rea_l_to_smn import (
    OBSERVATION_PARAMETERS,
)


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (
    ROOT
    / "case_studies"
    / "swiss_200m"
    / "validation"
    / "compare_wind_climatology_to_smn.py"
)
VALIDATOR = (
    ROOT
    / "case_studies"
    / "swiss_200m"
    / "validation"
    / "validate_wind_climatology_output.py"
)
COMPACTOR = (
    ROOT
    / "case_studies"
    / "swiss_200m"
    / "validation"
    / "compact_wind_climatology_output.py"
)


def write_static(path: Path) -> tuple[float, float]:
    y, x = np.mgrid[:5, :5]
    latitude = 46.0 + y * 0.001
    longitude = 7.0 + x * 0.001 / np.cos(np.deg2rad(46.0))
    with netCDF4.Dataset(path, "w") as dataset:
        dataset.createDimension("y", 5)
        dataset.createDimension("x", 5)
        dataset.hicar_dx_m = 100.0
        for name, values in (
            ("lat", latitude),
            ("lon", longitude),
            ("topo", np.full((5, 5), 500.0)),
            ("landmask", np.ones((5, 5))),
        ):
            variable = dataset.createVariable(name, "f8", ("y", "x"))
            variable[:] = values
    return float(latitude[2, 2]), float(longitude[2, 2])


def write_output(path: Path, *, continued: bool = False) -> None:
    hourly_surface = (
        "u10m_mean_1h",
        "v10m_mean_1h",
        "wind_speed_10m_mean_1h",
        "wind_speed_10m_10min_max_1h",
    )
    hourly_agl = (
        "u_agl_mean_1h",
        "v_agl_mean_1h",
        "wind_speed_agl_mean_1h",
        "wind_speed_agl_10min_max_1h",
    )
    with netCDF4.Dataset(path, "w") as dataset:
        dataset.createDimension("time", 1 if continued else 2)
        dataset.createDimension("y", 5)
        dataset.createDimension("height_agl", 7)
        dataset.createDimension("x", 5)
        time = dataset.createVariable("time", "f8", ("time",))
        time.units = "seconds since 2020-01-01 00:00:00"
        time.calendar = "standard"
        time[:] = [3600.0] if continued else [0.0, 3600.0]
        terminal = 0 if continued else 1
        height = dataset.createVariable("height_agl", "f8", ("height_agl",))
        height[:] = (50, 75, 100, 125, 150, 200, 250)
        for name in hourly_surface:
            variable = dataset.createVariable(
                name, "f8", ("time", "y", "x"), fill_value=-9999.0
            )
            variable.cell_methods = (
                "time: maximum (interval: 10 minutes)"
                if "10min_max" in name
                else "time: mean (interval: 1 hour)"
            )
            if not continued:
                variable[0] = -9999.0
            variable[terminal] = {
                "u10m_mean_1h": 5.0,
                "v10m_mean_1h": 0.0,
                "wind_speed_10m_mean_1h": 5.0,
                "wind_speed_10m_10min_max_1h": 6.0,
            }[name]
        for name in hourly_agl:
            variable = dataset.createVariable(
                name,
                "f8",
                ("time", "y", "height_agl", "x"),
                fill_value=-9999.0,
            )
            variable.cell_methods = (
                "time: maximum (interval: 10 minutes)"
                if "10min_max" in name
                else "time: mean (interval: 1 hour)"
            )
            if not continued:
                variable[0] = -9999.0
            variable[terminal] = {
                "u_agl_mean_1h": 5.0,
                "v_agl_mean_1h": 0.0,
                "wind_speed_agl_mean_1h": 5.0,
                "wind_speed_agl_10min_max_1h": 6.0,
            }[name]


def write_observations(path: Path, latitude: float, longitude: float) -> None:
    header = ["meas_site", "termin", "latitude", "longitude", "elev", "nat_abbr"]
    row = ["10", "20200101010000", str(latitude), str(longitude), "500", "TST"]
    for parameter in OBSERVATION_PARAMETERS:
        header.extend([parameter, "pi", "mi", "dq", "uc"])
        value = {
            "fkl010h0": "5.0",
            "dkl010h0": "270.0",
        }.get(parameter, "")
        row.extend([value, "", "", "4" if value else "", ""])
    path.write_text(";".join(header) + "\n" + ";".join(row) + "\n")


def test_hourly_wind_climatology_verifies_against_smn_and_skips_cold_start(
    tmp_path: Path,
) -> None:
    static = tmp_path / "static.nc"
    output = tmp_path / "output.nc"
    observations = tmp_path / "observations.csv"
    report = tmp_path / "report.json"
    latitude, longitude = write_static(static)
    write_output(output)
    write_observations(observations, latitude, longitude)

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--static-file",
            str(static),
            "--output-file",
            str(output),
            "--observations",
            str(observations),
            "--report",
            str(report),
        ],
        text=True,
        capture_output=True,
    )

    assert completed.returncode == 0, completed.stderr
    result = json.loads(report.read_text())
    assert result["status"] == "pass"
    assert result["pair_accounting"] == {
        "accepted_pair_count": 1,
        "candidate_station_time_count": 1,
        "cold_start_or_partial_hour_record_count": 1,
    }
    statistics = result["statistics"]
    assert statistics["scalar_mean_speed_m_s"]["bias"] == 0.0
    assert statistics["direction_degrees"]["circular_bias_degrees"] == 0.0
    maximum = statistics["maximum_of_ten_minute_means_m_s"]
    assert maximum["mean"] == 6.0
    assert maximum["ge_hourly_scalar_mean_count"] == 1


def test_wind_climatology_output_contract_and_restart_are_bitwise(tmp_path: Path) -> None:
    output = tmp_path / "output.nc"
    restarted = tmp_path / "restarted.nc"
    report = tmp_path / "validation.json"
    write_output(output)
    write_output(restarted, continued=True)

    completed = subprocess.run(
        [
            sys.executable,
            str(VALIDATOR),
            "--continuous",
            str(output),
            "--restarted",
            str(restarted),
            "--report",
            str(report),
        ],
        text=True,
        capture_output=True,
    )

    assert completed.returncode == 0, completed.stderr
    result = json.loads(report.read_text())
    assert result["status"] == "pass"
    assert all(result["restart_comparison"]["bitwise_equal"].values())
    assert result["continuous"]["invariants"]["10m"] == {
        "finite_count": 25,
        "scalar_mean_below_vector_mean_count": 0,
        "ten_minute_max_below_hourly_mean_count": 0,
    }


def test_compacted_wind_climatology_is_lossless_and_published_atomically(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source.nc"
    compacted = tmp_path / "compacted.nc"
    report = tmp_path / "compression.json"
    write_output(source)

    completed = subprocess.run(
        [
            sys.executable,
            str(COMPACTOR),
            str(source),
            str(compacted),
            "--report",
            str(report),
        ],
        text=True,
        capture_output=True,
    )

    assert completed.returncode == 0, completed.stderr
    result = json.loads(report.read_text())
    assert result["status"] == "pass"
    assert result["deflate_level"] == 1
    assert result["shuffle"] is True
    assert compacted.is_file()
    assert not (tmp_path / ".compacted.nc.partial").exists()


def test_segment_checks_each_hour_and_sustained_wind_on_continuation(tmp_path: Path) -> None:
    from case_studies.swiss_200m.validation.validate_segment import require_hourly_wind_outputs

    path = tmp_path / "first.nc"
    write_output(path)
    start = datetime(2020, 1, 1)
    hours = [start, start + timedelta(hours=1)]
    report = require_hourly_wind_outputs({path: hours}, cold_start=start, maximum_speed_ms=6.0)
    assert report["wind10m_10min_max_ms"] == report["wind50m_10min_max_ms"] == 6.0
    with pytest.raises(SystemExit, match="ten-minute sustained wind exceeds"):
        require_hourly_wind_outputs({path: hours}, cold_start=start, maximum_speed_ms=5.5)
    with pytest.raises(SystemExit, match="missing or nonfinite"):
        require_hourly_wind_outputs({path: hours}, cold_start=None, maximum_speed_ms=None)
    with netCDF4.Dataset(path, "r+") as output:
        output["u10m_mean_1h"][1, 2, 2] = output["u10m_mean_1h"]._FillValue
    with pytest.raises(SystemExit, match="u10m_mean_1h has 1 missing"):
        require_hourly_wind_outputs({path: hours}, cold_start=start, maximum_speed_ms=None)


def test_hourly_validation_rejects_a_missing_intermediate_hour(tmp_path: Path) -> None:
    from case_studies.swiss_200m.validation.validate_wind_climatology_output import validate_file

    path = tmp_path / "source.nc"
    broken_path = tmp_path / "broken.nc"
    write_output(path)
    with netCDF4.Dataset(path) as source, netCDF4.Dataset(broken_path, "w") as broken:
        for name, dim in source.dimensions.items():
            broken.createDimension(name, 3 if name == "time" else len(dim))
        for name, variable in source.variables.items():
            target = broken.createVariable(
                name, variable.dtype, variable.dimensions,
                fill_value=getattr(variable, "_FillValue", None),
            )
            if name == "time":
                target.units = variable.units
                target[:] = [0.0, 3600.0, 7200.0]
            elif "time" in variable.dimensions:
                target[0] = variable[0]
                target[2] = variable[1]
            else:
                target[:] = variable[:]
    report, _ = validate_file(broken_path)
    assert any("01:00:00" in failure and "missing" in failure for failure in report["failures"])


@pytest.mark.parametrize(
    ("mean", "maximum", "severity", "message"),
    [
        (4.988, 4.979, None, None),
        (4.8, 6.0, "warnings", "scalar mean below vector magnitude"),
        (5.0, 4.8, "warnings", "ten-minute maximum below hourly mean"),
        (4.5, 6.0, "failures", "scalar mean below vector magnitude"),
        (5.0, 4.5, "failures", "ten-minute maximum below hourly mean"),
        (5.0, -0.001, "failures", "negative speeds"),
    ],
)
def test_hourly_invariants_allow_packing_roundoff_and_catch_larger_errors(
    tmp_path: Path, mean: float, maximum: float, severity: str | None, message: str | None
) -> None:
    from case_studies.swiss_200m.validation.validate_wind_climatology_output import validate_file

    path = tmp_path / "wind.nc"
    write_output(path)
    with netCDF4.Dataset(path, "r+") as dataset:
        dataset["wind_speed_agl_mean_1h"][1, 2, 6, 2] = mean
        dataset["wind_speed_agl_10min_max_1h"][1, 2, 6, 2] = maximum
    report, _ = validate_file(path)
    if severity is None:
        assert report["failures"] == []
        assert report["warnings"] == []
    else:
        assert any(message in detail for detail in report[severity])
        if severity == "warnings":
            assert report["failures"] == []


def test_hourly_segment_cli_publishes_validated_wind_and_rejects_duplicate_times(tmp_path: Path):
    from case_studies.swiss_200m.validation import validate_segment

    output_dir = tmp_path / "output"
    output_dir.mkdir()
    write_output(output_dir / "model.nc")
    restart = tmp_path / "restart.nc"
    with netCDF4.Dataset(restart, "w") as dataset:
        dataset.createDimension("time", 1)
        time = dataset.createVariable("time", "f8", ("time",))
        time.units = "hours since 2020-01-01 00:00:00"
        time[:] = [1.0]
        for name, value in (("potential_temperature", 280), ("temperature", 280),
                            ("pressure", 90000), ("density", 1), ("qv", 0.01),
                            ("u", 1), ("v", 2), ("w", 0)):
            dataset.createVariable(name, "f4", ("time",))[:] = value
        dataset.setncatts(validate_segment.expected_physics("rrtmgp"))
        dataset.setncatts({
            "wind.alpha_const": 1.0, "rad.update_interval_rad": 600,
            "rad.tzone": 0.0, "rad.terrain_refl_radius": 1500,
            "domain.height_lowest_level": 20.0,
        })
    forcing_list = tmp_path / "forcing.txt"
    forcing_list.write_text("first.nc\nsecond.nc\n")
    command = [
        sys.executable, str(Path(validate_segment.__file__)), "--output-dir", str(output_dir),
        "--restart", str(restart), "--start", "2020-01-01T00:00:00",
        "--end", "2020-01-01T01:00:00", "--output-profile", "wind_climatology",
        "--output-interval", "3600", "--forcing-list", str(forcing_list),
        "--max-sustained-wind-speed-ms", "60",
    ]
    completed = subprocess.run(command, capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report["wind_speed_bounds"] is None
    assert report["sustained_wind_speed_bounds"]["wind50m_10min_max_ms"] == 6.0
    reviewed = command + ["--max-sustained-wind-speed-10m-ms", "80"]
    with netCDF4.Dataset(output_dir / "model.nc", "r+") as output:
        output["wind_speed_10m_10min_max_1h"][1, 2, 2] = 72
    completed = subprocess.run(reviewed, capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report["sustained_wind_speed_bounds"]["wind10m_limit_ms"] == 80
    assert "above the 60 m/s advisory threshold" in report["validation_warnings"][0]
    with netCDF4.Dataset(output_dir / "model.nc", "r+") as output:
        output["wind_speed_10m_10min_max_1h"][1, 2, 2] = 81
    completed = subprocess.run(reviewed, capture_output=True, text=True)
    assert completed.returncode == 42
    assert "80 m/s at 10 m" in completed.stderr
    with netCDF4.Dataset(output_dir / "model.nc", "r+") as output:
        output["wind_speed_10m_10min_max_1h"][1, 2, 2] = 72
        output["wind_speed_agl_10min_max_1h"][1, 2, 0, 2] = 61
    completed = subprocess.run(reviewed, capture_output=True, text=True)
    assert completed.returncode == 42
    assert "60 m/s at 50 m" in completed.stderr
    with netCDF4.Dataset(output_dir / "model.nc", "r+") as output:
        temperature = output.createVariable("taix", "f4", ("time", "y", "x"))
        temperature.units = "K"
        temperature[:] = 250
        output["wind_speed_10m_10min_max_1h"][1, 2, 2] = 92
        output["wind_speed_agl_10min_max_1h"][1, 2, 0, 2] = 71
    mach_review = reviewed + ["--max-hourly-wind-mach", "0.5"]
    completed = subprocess.run(mach_review, capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report["sustained_wind_speed_bounds"]["estimated_peak_mach"] == pytest.approx(
        92 / np.sqrt(1.4 * 287.05 * 250)
    )
    assert "60 m/s advisory threshold" in report["validation_warnings"][0]
    with netCDF4.Dataset(output_dir / "model.nc", "r+") as output:
        output["wind_speed_agl_10min_max_1h"][1, 2, -1, 2] = 160
    completed = subprocess.run(mach_review, capture_output=True, text=True)
    assert completed.returncode == 42
    assert "exceeds 0.5" in completed.stderr
    with netCDF4.Dataset(output_dir / "model.nc", "r+") as output:
        output["wind_speed_agl_10min_max_1h"][1, 2, -1, 2] = np.nan
    completed = subprocess.run(mach_review, capture_output=True, text=True)
    assert completed.returncode == 42
    assert "missing or nonfinite" in completed.stderr
    write_output(output_dir / "duplicate.nc")
    completed = subprocess.run(command, capture_output=True, text=True)
    assert completed.returncode == 42
    assert "(4) do not equal expected" in completed.stderr
