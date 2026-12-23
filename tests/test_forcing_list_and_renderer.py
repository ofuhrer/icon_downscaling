from __future__ import annotations

from pathlib import Path
import subprocess
import sys

import netCDF4
import numpy as np

from preprocessing.hicarprep.cli import parser as hicarprep_parser


ROOT = Path(__file__).resolve().parents[1]
RENDERER = ROOT / "case_studies/swiss_200m/scripts/render_hicar_namelist.py"
SEGMENT_WRAPPER = ROOT / "case_studies/swiss_200m/scripts/run_rea_l_stream_chunk_balfrin.sbatch"


def test_hicarprep_sparse_boundary_output_is_optional() -> None:
    args = hicarprep_parser().parse_args(
        [
            "prepare-hicar-forcing",
            "--icon-state",
            "native.nc",
            "--static",
            "static.nc",
            "--target-sst",
            "sst.nc",
            "--weights",
            "weights.nc",
            "--output",
            "forcing.nc",
        ]
    )
    assert args.boundary is None


def static_file(path: Path, *, land_climatology: bool = False, dx: int | None = None) -> None:
    with netCDF4.Dataset(path, "w") as dataset:
        dataset.createDimension("soil_layer", 4)
        dataset.createDimension("level", 80)
        dataset.createDimension("half_level", 81)
        dataset.createDimension("azimuth", 90)
        for axis in ("y", "x"):
            dataset.createDimension(axis, 3 if dx else 1)
            if dx:
                dataset.createVariable(axis, "f8", (axis,))[:] = [-dx, 0, dx]
        for name in ("lat", "lon", "topo", "landmask", "landuse", "swe", "snow_height"):
            dataset.createVariable(name, "f4", ("y", "x"))[:] = 0.0
        dataset.createVariable("soil_type_layer", "i2", ("soil_layer", "y", "x"))[:] = 6
        dataset.createVariable("hlm", "f4", ("azimuth", "y", "x"))[:] = 90.0
        dataset.createVariable("svf", "f4", ("y", "x"))[:] = 1.0
        dataset.createVariable("slope_rad", "f4", ("y", "x"))[:] = 0.0
        dataset.createVariable("aspect_rad", "f4", ("y", "x"))[:] = 0.0
        if land_climatology:
            dataset.createDimension("month", 12)
            dataset.createVariable("VEGFRA", "f4", ("month", "y", "x"))[:] = 50.0
            dataset.createVariable("LAI", "f4", ("y", "x"))[:] = 2.0
            dataset.createVariable("ALBEDO", "f4", ("y", "x"))[:] = 0.2
            dataset.createVariable("vegetation_fraction_max", "f4", ("y", "x"))[:] = 80.0
            dataset.createVariable("snow_temperature_initial", "f4", ("y", "x"))[:] = 270.0
        hhl = np.linspace(0.0, 15_000.0, 81)
        dataset.createVariable("HHL", "f4", ("half_level", "y", "x"))[:] = hhl[:, None, None]
        dataset.createVariable("HFL", "f4", ("level", "y", "x"))[:] = (
            0.5 * (hhl[:-1] + hhl[1:])
        )[:, None, None]
        dataset.sleve_nz = 80
        dataset.sleve_model_top_m = 15_000.0
        dataset.sleve_lowest_layer_m = 20.0
        dataset.sleve_stretch_factor = 0.65
        dataset.required_minimum_sleve_layer_thickness_m = 12.0


def input_pair(root: Path, hour: int) -> tuple[Path, Path]:
    forcing = root / f"forcing_{hour}.nc"
    boundary = root / f"forcing_{hour}.lbc.nc"
    with netCDF4.Dataset(forcing, "w") as dataset:
        dataset.createDimension("time", 1)
        variable = dataset.createVariable("time", "f8", ("time",))
        variable.units = "hours since 2020-01-01 00:00:00"
        variable[:] = hour
        dataset.product_type = "hicarprep_target_forcing_record"
        dataset.water_representation = "dry-air mixing ratio"
    with netCDF4.Dataset(boundary, "w") as dataset:
        dataset.product_type = "hicar_lateral_boundary_state"
        dataset.valid_time = f"2020-01-01T{hour:02d}:00:00Z"
    Path(f"{forcing}.ready").touch()
    Path(f"{boundary}.ready").touch()
    return forcing, boundary


def test_renderer_has_one_explicit_hicarprep_configuration(tmp_path: Path) -> None:
    static = tmp_path / "static.nc"
    static_file(static)
    pairs = [input_pair(tmp_path, hour) for hour in range(3)]
    forcing_list = tmp_path / "forcing.txt"
    boundary_list = tmp_path / "lbc.txt"
    forcing_list.write_text("".join(f'"{forcing}"\n' for forcing, _ in pairs))
    boundary_list.write_text("".join(f'"{boundary}"\n' for _, boundary in pairs))
    namelist = tmp_path / "input.nml"
    result = subprocess.run(
        [
            sys.executable, str(RENDERER), "--static-file", str(static),
            "--forcing-file-list", str(forcing_list),
            "--start-date", "2020-01-01 00:00:00", "--end-date", "2020-01-01 02:00:00",
            "--output-profile", "debug", "--output-dir", str(tmp_path / "output"),
            "--restart-dir", str(tmp_path / "restart"), "--output", str(namelist),
        ],
        text=True, capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    text = namelist.read_text()
    for setting in (
        "debug = .False.", "qcvar = 'QC'", "qivar = 'QI'", "wvar = 'W'",
        "sst_var = 'SST'",
        "qv_is_spec_humidity = .False.", "relax_filters = .True.",
        "soiltexture_var = 'soil_type_layer'", "nmp_opt_sfc = 1",
        "nmp_dveg = 3", "nmp_opt_soil = 2",
        "Sx = .True.", "advect_density = .True.", "alpha_const = 1.0",
        "Sx_dmax = 600.0", "TPI_dmax = 4000.0", "TPI_scale = 200.0",
        "rad = 'rrtmgp'", "terrain_shading = .True.",
        "terrain_direct_sw = .True.", "terrain_diffuse_sw = .True.",
        "terrain_reflected_sw = .False.", "terrain_longwave = .False.",
        "height_lowest_level = 20.0", "model_top_height = 15000.0",
        "cfl_reduction_factor = 1.6", "update_interval_rad = 600.0",
        "rrtmgp_block_N = 256",
    ):
        assert setting in text
    assert "sparse_lbc_file_list" not in text


def test_renderer_selects_rrtmg_without_rrtmgp_block_stanza(tmp_path: Path) -> None:
    static = tmp_path / "static.nc"
    static_file(static)
    pairs = [input_pair(tmp_path, hour) for hour in range(2)]
    forcing_list = tmp_path / "forcing.txt"
    forcing_list.write_text("".join(f'"{forcing}"\n' for forcing, _ in pairs))
    namelist = tmp_path / "input.nml"
    result = subprocess.run(
        [
            sys.executable, str(RENDERER), "--static-file", str(static),
            "--forcing-file-list", str(forcing_list),
            "--start-date", "2020-01-01 00:00:00",
            "--end-date", "2020-01-01 01:00:00",
            "--radiation-scheme", "rrtmg",
            "--output-dir", str(tmp_path / "output"),
            "--restart-dir", str(tmp_path / "restart"),
            "--output", str(namelist),
        ],
        text=True, capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    text = namelist.read_text()
    assert "rad = 'rrtmg'" in text
    assert "rrtmgp_block_N" not in text


def test_renderer_wind_climatology_profile_is_hourly_and_lean(tmp_path: Path) -> None:
    static = tmp_path / "static.nc"
    static_file(static)
    pairs = [input_pair(tmp_path, hour) for hour in range(2)]
    forcing_list = tmp_path / "forcing.txt"
    forcing_list.write_text("".join(f'"{forcing}"\n' for forcing, _ in pairs))
    namelist = tmp_path / "input.nml"

    base = [
        sys.executable,
        str(RENDERER),
        "--static-file",
        str(static),
        "--forcing-file-list",
        str(forcing_list),
        "--start-date",
        "2020-01-01 00:00:00",
        "--end-date",
        "2020-01-01 01:00:00",
        "--output-profile",
        "wind_climatology",
        "--output-dir",
        str(tmp_path / "output"),
        "--restart-dir",
        str(tmp_path / "restart"),
        "--output",
        str(namelist),
    ]

    rejected = subprocess.run(base, text=True, capture_output=True)
    assert rejected.returncode != 0
    assert "--output-interval 3600" in rejected.stderr

    accepted = subprocess.run(
        [*base[:-2], "--output-interval", "3600", *base[-2:]],
        text=True,
        capture_output=True,
    )
    assert accepted.returncode == 0, accepted.stderr
    text = namelist.read_text()
    output_vars = text.split("output_vars =", maxsplit=1)[1].split("/", maxsplit=1)[0]
    assert "outputinterval = 3600" in text
    for variable in (
        "u_agl_mean_1h",
        "v_agl_mean_1h",
        "wind_speed_agl_mean_1h",
        "wind_speed_agl_10min_max_1h",
        "u10m_mean_1h",
        "v10m_mean_1h",
        "wind_speed_10m_mean_1h",
        "wind_speed_10m_10min_max_1h",
        "psfc",
        "taix",
        "hus2m",
        "ustar",
        "sfc_Ri",
        "hpbl",
    ):
        assert f"'{variable}'" in output_vars
    for excluded in ("soil_temperature", "soil_water_content", "rsds", "lwtr"):
        assert f"'{excluded}'" not in output_vars


def test_segment_wrapper_stages_both_radiation_support_sets() -> None:
    text = SEGMENT_WRAPPER.read_text()
    assert "for asset in NoahmpTable.TBL rrtmg_support rrtmgp_support mp_support" in text


def test_segment_wrapper_gpu_metrics_sampling_is_explicit_and_default_off() -> None:
    text = SEGMENT_WRAPPER.read_text()
    assert "HICAR_GPU_METRICS_INTERVAL_SECONDS:-0" in text
    assert "gpu_metrics_first_node.csv" in text
    assert "--query-gpu=index,memory.used,memory.total,utilization.gpu" in text


def test_renderer_restart_override_is_explicit_and_default_off(tmp_path: Path) -> None:
    static = tmp_path / "static.nc"
    static_file(static)
    pairs = [input_pair(tmp_path, hour) for hour in range(2)]
    forcing_list = tmp_path / "forcing.txt"
    forcing_list.write_text("".join(f'"{forcing}"\n' for forcing, _ in pairs))

    def render(*extra: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(RENDERER),
                "--static-file",
                str(static),
                "--forcing-file-list",
                str(forcing_list),
                "--start-date",
                "2020-01-01 00:00:00",
                "--end-date",
                "2020-01-01 01:00:00",
                "--output-dir",
                str(tmp_path / "output"),
                "--restart-dir",
                str(tmp_path / "restart"),
                "--restart-from",
                "2020-01-01 00:00:00",
                *extra,
                "--output",
                str(tmp_path / "input.nml"),
            ],
            text=True,
            capture_output=True,
        )

    result = render()
    assert result.returncode == 0, result.stderr
    assert "override_check = .False." in (tmp_path / "input.nml").read_text()
    assert "wind_iterations = 2" in (tmp_path / "input.nml").read_text()

    reference = (tmp_path / "input.nml").read_text()
    assert "thermal = .False." in reference
    result = render("--enable-thermal")
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "input.nml").read_text() == reference.replace(
        "thermal = .False.", "thermal = .True."
    )

    result = render("--restart-override-check", "--wind-iterations", "3")
    assert result.returncode == 0, result.stderr
    assert "override_check = .True." in (tmp_path / "input.nml").read_text()
    assert "wind_iterations = 3" in (tmp_path / "input.nml").read_text()

    wrapper = SEGMENT_WRAPPER.read_text()
    assert "HICAR_RESTART_OVERRIDE_CHECK" in wrapper
    assert "restart_override_check" in wrapper


def test_segment_wrapper_uses_validated_build_provenance_for_hicar_identity() -> None:
    text = SEGMENT_WRAPPER.read_text()
    assert "build_provenance=${HICAR_BUILD_PROVENANCE:?}" in text
    assert '"hicar_build_provenance": provenance' in text
    assert 'r"[0-9a-f]{40}"' in text
    assert 'commit = "unknown"' not in text
    assert 'check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}"' in text


def test_renderer_retains_explicit_sparse_lbc_support(tmp_path: Path) -> None:
    static = tmp_path / "static.nc"
    static_file(static)
    pairs = [input_pair(tmp_path, hour) for hour in range(2)]
    forcing_list = tmp_path / "forcing.txt"
    boundary_list = tmp_path / "lbc.txt"
    forcing_list.write_text("".join(f'"{forcing}"\n' for forcing, _ in pairs))
    boundary_list.write_text("".join(f'"{boundary}"\n' for _, boundary in pairs))
    namelist = tmp_path / "input.nml"
    result = subprocess.run(
        [
            sys.executable,
            str(RENDERER),
            "--static-file",
            str(static),
            "--forcing-file-list",
            str(forcing_list),
            "--sparse-lbc-file-list",
            str(boundary_list),
            "--start-date",
            "2020-01-01 00:00:00",
            "--end-date",
            "2020-01-01 01:00:00",
            "--output-dir",
            str(tmp_path / "output"),
            "--restart-dir",
            str(tmp_path / "restart"),
            "--output",
            str(namelist),
        ],
        text=True,
        capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    assert f"sparse_lbc_file_list = '{boundary_list.resolve()}'" in namelist.read_text()


def test_renderer_accepts_a_causal_radiation_cadence(tmp_path: Path) -> None:
    static = tmp_path / "static.nc"
    static_file(static)
    pairs = [input_pair(tmp_path, hour) for hour in range(2)]
    forcing_list = tmp_path / "forcing.txt"
    boundary_list = tmp_path / "lbc.txt"
    forcing_list.write_text("".join(f'"{forcing}"\n' for forcing, _ in pairs))
    boundary_list.write_text("".join(f'"{boundary}"\n' for _, boundary in pairs))
    namelist = tmp_path / "input.nml"
    result = subprocess.run(
        [
            sys.executable, str(RENDERER), "--static-file", str(static),
            "--forcing-file-list", str(forcing_list),
            "--sparse-lbc-file-list", str(boundary_list),
            "--start-date", "2020-01-01 00:00:00",
            "--end-date", "2020-01-01 01:00:00",
            "--output-dir", str(tmp_path / "out"),
            "--restart-dir", str(tmp_path / "restart"),
            "--radiation-update-interval", "3600",
            "--output", str(namelist),
        ],
        text=True, capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    assert "update_interval_rad = 3600.0" in namelist.read_text()


def test_renderer_accepts_dynamic_wind_alpha(tmp_path: Path) -> None:
    static = tmp_path / "static.nc"
    static_file(static)
    pairs = [input_pair(tmp_path, hour) for hour in range(2)]
    forcing_list = tmp_path / "forcing.txt"
    boundary_list = tmp_path / "lbc.txt"
    forcing_list.write_text("".join(f'"{forcing}"\n' for forcing, _ in pairs))
    boundary_list.write_text("".join(f'"{boundary}"\n' for _, boundary in pairs))
    namelist = tmp_path / "input.nml"
    result = subprocess.run(
        [
            sys.executable, str(RENDERER), "--static-file", str(static),
            "--forcing-file-list", str(forcing_list),
            "--sparse-lbc-file-list", str(boundary_list),
            "--start-date", "2020-01-01 00:00:00",
            "--end-date", "2020-01-01 01:00:00",
            "--output-dir", str(tmp_path / "out"),
            "--restart-dir", str(tmp_path / "restart"),
            "--alpha-const", "-1",
            "--output", str(namelist),
        ],
        text=True, capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    assert "alpha_const = -1.0" in namelist.read_text()


def test_renderer_rejects_static_geometry_that_does_not_match_the_namelist(
    tmp_path: Path,
) -> None:
    static = tmp_path / "static.nc"
    static_file(static)
    with netCDF4.Dataset(static, "a") as dataset:
        dataset.sleve_lowest_layer_m = 26.0
    pairs = [input_pair(tmp_path, hour) for hour in range(2)]
    forcing_list = tmp_path / "forcing.txt"
    boundary_list = tmp_path / "lbc.txt"
    forcing_list.write_text("".join(f'"{forcing}"\n' for forcing, _ in pairs))
    boundary_list.write_text("".join(f'"{boundary}"\n' for _, boundary in pairs))
    result = subprocess.run(
        [
            sys.executable,
            str(RENDERER),
            "--static-file",
            str(static),
            "--forcing-file-list",
            str(forcing_list),
            "--sparse-lbc-file-list",
            str(boundary_list),
            "--start-date",
            "2020-01-01 00:00:00",
            "--end-date",
            "2020-01-01 01:00:00",
            "--output-dir",
            str(tmp_path / "out"),
            "--restart-dir",
            str(tmp_path / "restart"),
            "--output",
            str(tmp_path / "input.nml"),
        ],
        text=True,
        capture_output=True,
    )
    assert result.returncode != 0
    assert "SLEVE settings do not match" in result.stderr


def test_renderer_rejects_mismatched_lbc_times(tmp_path: Path) -> None:
    static = tmp_path / "static.nc"
    static_file(static)
    pairs = [input_pair(tmp_path, hour) for hour in range(2)]
    with netCDF4.Dataset(pairs[1][1], "a") as dataset:
        dataset.valid_time = "2020-01-01T03:00:00Z"
    forcing_list = tmp_path / "forcing.txt"
    boundary_list = tmp_path / "lbc.txt"
    forcing_list.write_text("".join(f'"{forcing}"\n' for forcing, _ in pairs))
    boundary_list.write_text("".join(f'"{boundary}"\n' for _, boundary in pairs))
    result = subprocess.run(
        [sys.executable, str(RENDERER), "--static-file", str(static),
         "--forcing-file-list", str(forcing_list), "--sparse-lbc-file-list", str(boundary_list),
         "--start-date", "2020-01-01 00:00:00", "--end-date", "2020-01-01 01:00:00",
         "--output-dir", str(tmp_path / "out"), "--restart-dir", str(tmp_path / "restart"),
         "--output", str(tmp_path / "input.nml")],
        text=True, capture_output=True,
    )
    assert result.returncode != 0
    assert "same two or more times" in result.stderr


def test_renderer_wires_available_land_climatology_and_snow_temperature(
    tmp_path: Path,
) -> None:
    static = tmp_path / "static.nc"
    static_file(static, land_climatology=True)
    pairs = [input_pair(tmp_path, hour) for hour in range(2)]
    forcing_list = tmp_path / "forcing.txt"
    boundary_list = tmp_path / "lbc.txt"
    forcing_list.write_text("".join(f'"{forcing}"\n' for forcing, _ in pairs))
    boundary_list.write_text("".join(f'"{boundary}"\n' for _, boundary in pairs))
    namelist = tmp_path / "input.nml"
    result = subprocess.run(
        [
            sys.executable,
            str(RENDERER),
            "--static-file",
            str(static),
            "--forcing-file-list",
            str(forcing_list),
            "--sparse-lbc-file-list",
            str(boundary_list),
            "--start-date",
            "2020-01-01 00:00:00",
            "--end-date",
            "2020-01-01 01:00:00",
            "--output-dir",
            str(tmp_path / "out"),
            "--restart-dir",
            str(tmp_path / "restart"),
            "--require-land-climatology",
            "--output",
            str(namelist),
        ],
        text=True,
        capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    text = namelist.read_text()
    for setting in (
        "snow_temp_var = 'snow_temperature_initial'",
        "vegfrac_var = 'VEGFRA'",
        "lai_var = 'LAI'",
        "albedo_var = 'ALBEDO'",
        "vegfracmax_var = 'vegetation_fraction_max'",
        "monthly_vegfrac = .True.",
    ):
        assert setting in text


def test_renderer_can_require_land_climatology(tmp_path: Path) -> None:
    static = tmp_path / "static.nc"
    static_file(static)
    pairs = [input_pair(tmp_path, hour) for hour in range(2)]
    forcing_list = tmp_path / "forcing.txt"
    boundary_list = tmp_path / "lbc.txt"
    forcing_list.write_text("".join(f'"{forcing}"\n' for forcing, _ in pairs))
    boundary_list.write_text("".join(f'"{boundary}"\n' for _, boundary in pairs))
    result = subprocess.run(
        [
            sys.executable,
            str(RENDERER),
            "--static-file",
            str(static),
            "--forcing-file-list",
            str(forcing_list),
            "--sparse-lbc-file-list",
            str(boundary_list),
            "--start-date",
            "2020-01-01 00:00:00",
            "--end-date",
            "2020-01-01 01:00:00",
            "--output-dir",
            str(tmp_path / "out"),
            "--restart-dir",
            str(tmp_path / "restart"),
            "--require-land-climatology",
            "--output",
            str(tmp_path / "input.nml"),
        ],
        text=True,
        capture_output=True,
    )
    assert result.returncode != 0
    assert "lacks required land climatology fields" in result.stderr


def test_streaming_renderer_defers_only_the_planned_tail(tmp_path: Path) -> None:
    static = tmp_path / "static.nc"
    static_file(static)
    forcing = [tmp_path / f"rea_l_hicar_20200101_{hour:02}00.nc" for hour in range(3)]
    for hour in range(2):
        source, _ = input_pair(tmp_path, hour)
        source.rename(forcing[hour])
        Path(f"{forcing[hour]}.ready").touch()
    forcing_list = tmp_path / "forcing.txt"
    forcing_list.write_text("".join(f'"{path}"\n' for path in forcing))
    namelist = tmp_path / "input.nml"
    command = [
        sys.executable, str(RENDERER), "--static-file", str(static),
        "--forcing-file-list", str(forcing_list), "--start-date", "2020-01-01T00:00:00",
        "--end-date", "2020-01-01T02:00:00", "--output-dir", str(tmp_path / "output"),
        "--restart-dir", str(tmp_path / "restart"), "--output", str(namelist),
        "--streaming-start-records", "2", "--rrtmgp-block-n", "160",
    ]
    rendered = subprocess.run(command, text=True, capture_output=True)
    assert rendered.returncode == 0, rendered.stderr
    assert "rrtmgp_block_N = 160" in namelist.read_text()
    checked = subprocess.run(command + ["--validate-forcing-only"], text=True, capture_output=True)
    assert checked.returncode != 0 and "forcing record is incomplete" in checked.stderr
    source, _ = input_pair(tmp_path, 2)
    source.rename(forcing[2])
    Path(f"{forcing[2]}.ready").touch()
    checked = subprocess.run(command + ["--validate-forcing-only"], text=True, capture_output=True)
    assert checked.returncode == 0, checked.stderr

def test_ridge_grid_physics_and_mismatch(tmp_path: Path) -> None:
    pairs = [input_pair(tmp_path, hour) for hour in range(2)]
    paths = tmp_path / "forcing.txt"
    paths.write_text("".join(f'"{f}"\n' for f, _ in pairs))
    output = tmp_path / "input.nml"
    for dx in [250, 200, 100, 50]:
        static = tmp_path / f"static-{dx}.nc"
        static_file(static, dx=dx)
        args = [
            sys.executable, str(RENDERER), "--static-file", str(static),
            "--forcing-file-list", str(paths),
            "--start-date", "2020-01-01 00:00:00", "--end-date", "2020-01-01 01:00:00",
            "--output-profile", "lidar", "--output-interval", "300",
            "--output-dir", str(tmp_path / "out"), "--restart-dir", str(tmp_path / "restart"),
            "--output", str(output), "--disable-relax-filters", "--target-dx", str(dx),
        ]
        result = subprocess.run(args, text=True, capture_output=True)
        assert result.returncode == 0, result.stderr
        nml = output.read_text()
        assert f"dx = {dx}.0" in nml
        assert f"terrain_smooth_windowsize = {1000 // dx}\n" in nml
        assert "relax_filters = .False." in nml
        assert "'u', 'v', 'w', 'z'" in nml
        args[-1] = "50" if dx != 50 else "200"
        result = subprocess.run(args, text=True, capture_output=True)
        assert result.returncode != 0 and "spacing differs" in result.stderr
