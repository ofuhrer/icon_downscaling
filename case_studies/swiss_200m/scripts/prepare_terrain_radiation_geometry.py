#!/usr/bin/env python3
"""Build audited HORAYZON geometry for the Swiss 200 m HICAR domain.

The target terrain is copied exactly from an existing HICAR static file.  A
driving-model terrain source supplies the outer horizon band, so horizon rays
never encounter an artificial file edge or a discontinuous high-resolution
DEM outside HICAR's relaxed lateral boundary.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sys
import tempfile

import netCDF4
import numpy as np


AZIMUTH_DEGREES = np.arange(0.0, 360.0, 4.0, dtype=np.float64)
HORAYZON_AZIMUTH_TOLERANCE_DEGREES = 5.0e-5
EGM2008_GRID_SHA256 = "4191d471eefebf24091b56dbc604353cb3b8cf8cc70e448bb9ae56a272bef17a"
EXPECTED_DX_M = 200.0


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def publish_ready(path: Path) -> str:
    digest = sha256(path)
    ready = Path(f"{path}.ready")
    temporary = ready.with_name(f".{ready.name}.tmp")
    temporary.write_text(f"sha256 {digest}  {path.name}\n", encoding="utf-8")
    os.replace(temporary, ready)
    return digest


def require_ready(path: Path) -> str:
    ready = Path(f"{path}.ready")
    if not path.is_file() or not ready.is_file():
        raise ValueError(f"published artifact is incomplete: {path}")
    fields = ready.read_text(encoding="utf-8").split()
    if len(fields) < 2 or fields[0] != "sha256":
        raise ValueError(f"ready marker has invalid syntax: {ready}")
    actual = sha256(path)
    if fields[1] != actual:
        raise ValueError(f"ready-marker checksum does not match {path}")
    return actual


def spacing(values: np.ndarray, name: str) -> float:
    delta = np.diff(np.asarray(values, dtype=np.float64))
    if delta.size == 0 or not np.all(np.isfinite(delta)) or np.any(delta <= 0.0):
        raise ValueError(f"{name} must be finite and strictly increasing")
    representative = float(np.median(delta))
    if not np.allclose(delta, representative, atol=1.0e-4, rtol=0.0):
        raise ValueError(f"{name} must be regularly spaced")
    return representative


def validate_horayzon_azimuths(azimuth_radians: np.ndarray) -> None:
    """Accept the selected sectors after HORAYZON's float32-radian storage."""
    azimuth_degrees = np.mod(np.rad2deg(azimuth_radians), 360.0)
    if azimuth_degrees.shape != AZIMUTH_DEGREES.shape or not np.allclose(
        azimuth_degrees,
        AZIMUTH_DEGREES,
        atol=HORAYZON_AZIMUTH_TOLERANCE_DEGREES,
        rtol=0.0,
    ):
        raise ValueError(f"HORAYZON returned unexpected azimuths: {azimuth_degrees}")


def tilted_surface_normals_v121(
    hray,
    x: np.ndarray,
    y: np.ndarray,
    z: np.ndarray,
    target_north: np.ndarray,
    target_normal: np.ndarray,
) -> np.ndarray:
    """Apply HORAYZON v1.2.1's padded rotation/slope array contract."""
    if x.shape != y.shape or x.shape != z.shape or x.ndim != 2:
        raise ValueError("slope coordinates must share one two-dimensional padded grid")
    target_shape = (x.shape[0] - 2, x.shape[1] - 2, 3)
    if target_north.shape != target_shape or target_normal.shape != target_shape:
        raise ValueError("target direction vectors do not match the unpadded slope grid")
    # v1.2.1 pads the target-grid rotation matrices by one cell internally;
    # these dimensions therefore match the explicitly padded slope coordinates.
    rotation = hray.transform.rotation_matrix_glob2loc(target_north, target_normal)
    if rotation.shape != (*x.shape, 3, 3):
        raise ValueError("HORAYZON rotation matrix does not match padded slope coordinates")
    tilted = hray.topo_param.slope_plane_meth(
        x, y, z, rot_mat=rotation, output_rot=True
    )
    if tilted.shape != (*x.shape, 3):
        raise ValueError("HORAYZON slope normals do not match padded slope coordinates")
    return tilted[1:-1, 1:-1]


def extension_cells(search_distance_km: float, dx_m: float) -> int:
    if search_distance_km <= 0.0:
        raise ValueError("horizon search distance must be positive")
    # One additional cell ensures that the last ray can intersect a complete
    # terrain-mesh cell at the requested distance.
    return int(math.ceil(search_distance_km * 1000.0 / dx_m)) + 1


def extended_axis(values: np.ndarray, cells: int, dx_m: float) -> np.ndarray:
    start = float(values[0]) - cells * dx_m
    return start + np.arange(values.size + 2 * cells, dtype=np.float64) * dx_m


def boundary_values(values: np.ndarray) -> np.ndarray:
    return np.concatenate((values[0], values[-1], values[1:-1, 0], values[1:-1, -1]))


def require_target_static(path: Path, expected_dx: float = EXPECTED_DX_M) -> dict:
    with netCDF4.Dataset(path) as dataset:
        missing = sorted({"x", "y", "lat", "lon", "topo"} - set(dataset.variables))
        if missing:
            raise ValueError("base static lacks variables: " + ", ".join(missing))
        x = np.asarray(dataset.variables["x"][:], dtype=np.float64)
        y = np.asarray(dataset.variables["y"][:], dtype=np.float64)
        topo = np.ma.asarray(dataset.variables["topo"][:]).filled(np.nan).astype(np.float32)
        if topo.shape != (y.size, x.size):
            raise ValueError("base topo dimensions do not match y,x")
        dx = spacing(x, "x")
        dy = spacing(y, "y")
        if not np.isclose(dx, expected_dx) or not np.isclose(dy, expected_dx):
            raise ValueError(f"selected Swiss target must be {expected_dx:g} m, got dx={dx}, dy={dy}")
        if not np.all(np.isfinite(topo)):
            raise ValueError("base topo contains non-finite values")
        projection = getattr(dataset, "hicar_projection", "")
        if not projection and "azimuthal_equidistant" in dataset.variables:
            projection = getattr(dataset.variables["azimuthal_equidistant"], "crs_wkt", "")
        if not projection:
            raise ValueError("base static lacks its projected CRS")
    return {"x": x, "y": y, "topo": topo, "projection": projection, "dx_m": dx}


def interpolate_driving_topography(
    source: Path,
    latitude: np.ndarray,
    longitude: np.ndarray,
    variable: str,
    latitude_variable: str,
    longitude_variable: str,
) -> np.ndarray:
    root = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(root / "scripts"))
    from prepare_static_inputs import interp_to_domain  # noqa: PLC0415

    return interp_to_domain(
        source,
        variable,
        latitude_variable,
        longitude_variable,
        latitude,
        longitude,
        "linear",
    ).astype(np.float32)


def prepare_extended_dem(
    base_static: Path,
    driving_topography: Path,
    output: Path,
    search_distance_km: float,
    driving_variable: str,
    driving_latitude_variable: str,
    driving_longitude_variable: str,
    max_edge_mismatch_m: float,
    expected_dx: float = EXPECTED_DX_M,
) -> dict:
    from pyproj import CRS, Transformer  # noqa: PLC0415

    target = require_target_static(base_static, expected_dx)
    border = extension_cells(search_distance_km, target["dx_m"])
    x_ext = extended_axis(target["x"], border, target["dx_m"])
    y_ext = extended_axis(target["y"], border, target["dx_m"])
    xx, yy = np.meshgrid(x_ext, y_ext)
    transformer = Transformer.from_crs(CRS.from_user_input(target["projection"]), "EPSG:4326", always_xy=True)
    longitude, latitude = transformer.transform(xx, yy)
    del xx, yy
    driving = interpolate_driving_topography(
        driving_topography,
        latitude,
        longitude,
        driving_variable,
        driving_latitude_variable,
        driving_longitude_variable,
    )
    if not np.all(np.isfinite(driving)):
        raise ValueError("driving topography does not cover the extended horizon domain")

    ys = slice(border, border + target["y"].size)
    xs = slice(border, border + target["x"].size)
    edge_difference = np.abs(boundary_values(driving[ys, xs] - target["topo"]))
    edge_max = float(np.max(edge_difference))
    edge_p99 = float(np.percentile(edge_difference, 99.0))
    if edge_max > max_edge_mismatch_m:
        raise ValueError(
            f"driving terrain disagrees with base-static edge by {edge_max:.3f} m; "
            f"limit is {max_edge_mismatch_m:.3f} m"
        )
    extended_topo = driving
    extended_topo[ys, xs] = target["topo"]

    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists() or Path(f"{output}.ready").exists():
        raise ValueError(f"refusing to overwrite extended DEM: {output}")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{output.name}.", suffix=".tmp", dir=output.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        with netCDF4.Dataset(temporary, "w", format="NETCDF4") as dataset:
            dataset.createDimension("x", x_ext.size)
            dataset.createDimension("y", y_ext.size)
            for name, values, dimensions, units in (
                ("x", x_ext, ("x",), "m"),
                ("y", y_ext, ("y",), "m"),
                ("lat", latitude, ("y", "x"), "degrees_north"),
                ("lon", longitude, ("y", "x"), "degrees_east"),
                ("topo", extended_topo, ("y", "x"), "m"),
            ):
                variable_out = dataset.createVariable(
                    name,
                    "f4",
                    dimensions,
                    zlib=len(dimensions) == 2,
                    complevel=2,
                    shuffle=len(dimensions) == 2,
                )
                variable_out[:] = values
                variable_out.units = units
            dataset.Conventions = "CF-1.8"
            dataset.generator = "prepare_terrain_radiation_geometry.py"
            dataset.target_static_sha256 = sha256(base_static)
            dataset.driving_topography_sha256 = sha256(driving_topography)
            dataset.source_vertical_datum = (
                "target interior: Copernicus DEM EGM2008 orthometric blended to REA-L-CH1 "
                "HSURF; outer band: REA-L-CH1 HSURF treated as mean-sea-level orthometric height"
            )
            dataset.target_y_start = border
            dataset.target_x_start = border
            dataset.target_ny = target["y"].size
            dataset.target_nx = target["x"].size
            dataset.search_distance_km = search_distance_km
            dataset.actual_extension_km = border * target["dx_m"] / 1000.0
            dataset.edge_mismatch_max_m = edge_max
            dataset.edge_mismatch_p99_m = edge_p99
            dataset.hicar_projection = target["projection"]
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
    digest = publish_ready(output)
    return {
        "path": str(output.resolve()),
        "sha256": digest,
        "shape_yx": [y_ext.size, x_ext.size],
        "target_slice": {"y_start": border, "x_start": border},
        "actual_extension_km": border * target["dx_m"] / 1000.0,
        "edge_mismatch_max_m": edge_max,
        "edge_mismatch_p99_m": edge_p99,
    }


def validate_extended_dem_reuse(
    extended_dem: Path,
    base_static: Path,
    driving_topography: Path,
    search_distance_km: float,
    max_edge_mismatch_m: float,
    expected_dx: float = EXPECTED_DX_M,
) -> dict:
    digest = require_ready(extended_dem)
    target = require_target_static(base_static, expected_dx)
    base_digest = sha256(base_static)
    driving_digest = sha256(driving_topography)
    with netCDF4.Dataset(extended_dem) as dataset:
        missing = sorted({"x", "y", "lat", "lon", "topo"} - set(dataset.variables))
        if missing:
            raise ValueError("reused extended DEM lacks variables: " + ", ".join(missing))
        if str(getattr(dataset, "target_static_sha256", "")) != base_digest:
            raise ValueError("reused extended DEM was built from a different base static")
        if str(getattr(dataset, "driving_topography_sha256", "")) != driving_digest:
            raise ValueError("reused extended DEM was built from different driving terrain")
        if not np.isclose(float(dataset.search_distance_km), search_distance_km):
            raise ValueError("reused extended DEM has a different horizon search distance")
        if float(dataset.actual_extension_km) < search_distance_km + expected_dx / 1000.0:
            raise ValueError("reused extended DEM lacks the complete outer mesh cell")
        if float(dataset.edge_mismatch_max_m) > max_edge_mismatch_m:
            raise ValueError("reused extended DEM exceeds the driving-terrain edge limit")
        y_start = int(dataset.target_y_start)
        x_start = int(dataset.target_x_start)
        target_ny = int(dataset.target_ny)
        target_nx = int(dataset.target_nx)
        if (target_ny, target_nx) != target["topo"].shape:
            raise ValueError("reused extended DEM target shape differs from base static")
        x = np.asarray(dataset.variables["x"][:], dtype=np.float64)
        y = np.asarray(dataset.variables["y"][:], dtype=np.float64)
        if not np.isclose(spacing(x, "reused extended x"), expected_dx) or not np.isclose(
            spacing(y, "reused extended y"), expected_dx
        ):
            raise ValueError(f"reused extended DEM spacing is not {expected_dx:g} m")
        if x_start < 1 or y_start < 1 or x_start + target_nx >= x.size or y_start + target_ny >= y.size:
            raise ValueError("reused extended DEM target slice lacks a terrain-mesh halo")
        target_slice = (
            slice(y_start, y_start + target_ny),
            slice(x_start, x_start + target_nx),
        )
        embedded_topo = np.asarray(dataset.variables["topo"][target_slice], dtype=np.float32)
        if not np.array_equal(embedded_topo, target["topo"]):
            raise ValueError("reused extended DEM does not embed base topo bit-for-bit")
        with netCDF4.Dataset(base_static) as base:
            for name in ("lat", "lon"):
                embedded = np.asarray(dataset.variables[name][target_slice], dtype=np.float64)
                selected = np.asarray(base.variables[name][:], dtype=np.float64)
                if not np.all(np.isfinite(embedded)) or np.max(np.abs(embedded - selected)) > 5.0e-5:
                    raise ValueError(f"reused extended DEM {name} does not align with the base static")
        for name in ("lat", "lon", "topo"):
            values = np.ma.asarray(dataset.variables[name][:]).filled(np.nan)
            if not np.all(np.isfinite(values)):
                raise ValueError(f"reused extended DEM {name} contains non-finite values")
        shape = dataset.variables["topo"].shape
        actual_extension_km = float(dataset.actual_extension_km)
    return {
        "path": str(extended_dem.resolve()),
        "sha256": digest,
        "shape_yx": list(shape),
        "actual_extension_km": actual_extension_km,
        "reused": True,
        "validated_against_current_sources": True,
    }


def egm2008_to_ellipsoidal(
    longitude: np.ndarray,
    latitude: np.ndarray,
    orthometric_height: np.ndarray,
    grid: Path,
) -> np.ndarray:
    from pyproj import CRS, datadir  # noqa: PLC0415
    from pyproj.transformer import TransformerGroup  # noqa: PLC0415

    grid_digest = sha256(grid)
    if grid_digest != EGM2008_GRID_SHA256:
        raise ValueError(
            f"unexpected EGM2008 grid checksum {grid_digest}; expected {EGM2008_GRID_SHA256}"
        )
    datadir.append_data_dir(str(grid.parent))
    group = TransformerGroup(CRS.from_epsg(9518), CRS.from_epsg(4979), always_xy=True)
    candidates = [
        transformer
        for transformer in group.transformers
        if "EGM2008 height (1)" in transformer.description
        and transformer.accuracy >= 0.0
        and transformer.accuracy <= 0.2
    ]
    if not group.best_available or not candidates:
        raise ValueError("the official EGM2008 grid transformation is not available to pyproj")
    transformer = candidates[0]
    result = np.empty(orthometric_height.shape, dtype=np.float32)
    for start in range(0, orthometric_height.shape[0], 128):
        stop = min(start + 128, orthometric_height.shape[0])
        _, _, converted = transformer.transform(
            longitude[start:stop], latitude[start:stop], orthometric_height[start:stop]
        )
        result[start:stop] = converted
    if not np.all(np.isfinite(result)):
        raise ValueError("EGM2008 conversion produced non-finite ellipsoidal heights")
    return result


def run_horayzon_v121(
    hray,
    vertices: np.ndarray,
    dem_shape: tuple[int, int],
    vec_norm_enu: np.ndarray,
    vec_north_enu: np.ndarray,
    y_start: int,
    x_start: int,
    target_x: np.ndarray,
    target_y_north_to_south: np.ndarray,
    search_distance_km: float,
    temporary_directory: Path,
) -> tuple[np.ndarray, np.ndarray]:
    """Run the pinned HORAYZON v1.2.1 file-output API and verify its schema."""
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".horayzon-horizon.", suffix=".nc", dir=temporary_directory
    )
    os.close(descriptor)
    horizon_path = Path(temporary_name)
    try:
        hray.horizon.horizon_gridded(
            vertices,
            dem_shape[0],
            dem_shape[1],
            vec_norm_enu,
            vec_north_enu,
            y_start,
            x_start,
            file_out=str(horizon_path),
            x_axis_val=np.asarray(target_x, dtype=np.float32),
            y_axis_val=np.asarray(target_y_north_to_south, dtype=np.float32),
            x_axis_name="x",
            y_axis_name="y",
            units="m",
            dist_search=search_distance_km,
            azim_num=90,
        )
        with netCDF4.Dataset(horizon_path) as dataset:
            missing = sorted({"x", "y", "azim", "horizon"} - set(dataset.variables))
            if missing:
                raise ValueError("HORAYZON horizon file lacks variables: " + ", ".join(missing))
            horizon_variable = dataset.variables["horizon"]
            if horizon_variable.dimensions != ("y", "x", "azim"):
                raise ValueError(
                    "HORAYZON v1.2.1 horizon dimensions must be (y,x,azim), got "
                    + str(horizon_variable.dimensions)
                )
            expected_shape = (vec_norm_enu.shape[0], vec_norm_enu.shape[1], 90)
            if horizon_variable.shape != expected_shape:
                raise ValueError(
                    f"HORAYZON horizon shape must be {expected_shape}, got {horizon_variable.shape}"
                )
            written_x = np.asarray(dataset.variables["x"][:], dtype=np.float32)
            written_y = np.asarray(dataset.variables["y"][:], dtype=np.float32)
            if not np.array_equal(written_x, np.asarray(target_x, dtype=np.float32)):
                raise ValueError("HORAYZON horizon x axis does not match the target slice")
            if not np.array_equal(
                written_y, np.asarray(target_y_north_to_south, dtype=np.float32)
            ):
                raise ValueError("HORAYZON horizon y axis does not match north-to-south target rows")
            horizon = np.ma.asarray(horizon_variable[:]).filled(np.nan).astype(np.float32)
            azimuth = np.asarray(dataset.variables["azim"][:], dtype=np.float32)
        if not np.all(np.isfinite(horizon)):
            raise ValueError("HORAYZON horizon contains non-finite values")
        return horizon, azimuth
    finally:
        horizon_path.unlink(missing_ok=True)


def compute_geometry(extended_dem: Path, output: Path, egm2008_grid: Path,
                     expected_dx: float = EXPECTED_DX_M) -> dict:
    try:
        import horayzon as hray  # noqa: PLC0415
    except ImportError as exc:
        raise ValueError("HORAYZON is not installed in the selected Python environment") from exc

    output.parent.mkdir(parents=True, exist_ok=True)
    with netCDF4.Dataset(extended_dem) as dataset:
        x = np.asarray(dataset.variables["x"][:], dtype=np.float64)
        y = np.asarray(dataset.variables["y"][:], dtype=np.float64)
        latitude = np.ma.asarray(dataset.variables["lat"][:]).filled(np.nan).astype(np.float64)
        longitude = np.ma.asarray(dataset.variables["lon"][:]).filled(np.nan).astype(np.float64)
        elevation = np.ma.asarray(dataset.variables["topo"][:]).filled(np.nan).astype(np.float64)
        y_start = int(dataset.target_y_start)
        x_start = int(dataset.target_x_start)
        target_ny = int(dataset.target_ny)
        target_nx = int(dataset.target_nx)
        search_distance_km = float(dataset.search_distance_km)
    if elevation.shape != latitude.shape or elevation.shape != longitude.shape:
        raise ValueError("extended DEM topo/lat/lon shapes differ")
    dx = spacing(x, "extended x")
    dy = spacing(y, "extended y")
    if not np.isclose(dx, expected_dx) or not np.isclose(dy, expected_dx):
        raise ValueError(f"extended DEM is not on the selected {expected_dx:g} m grid")

    # HORAYZON's curved-grid examples use north-to-south row order.  The HICAR
    # static is south-to-north, so compute flipped and restore HICAR order on
    # output.  Symmetric extension means the target slice is unchanged.
    latitude = latitude[::-1].copy()
    longitude = longitude[::-1].copy()
    elevation = elevation[::-1].copy()
    ellipsoidal = egm2008_to_ellipsoidal(longitude, latitude, elevation, egm2008_grid)
    x_ecef, y_ecef, z_ecef = hray.transform.lonlat2ecef(
        longitude, latitude, ellipsoidal, ellps="WGS84"
    )
    transformer = hray.transform.TransformerEcef2enu(
        lon_or=float(longitude[longitude.shape[0] // 2, longitude.shape[1] // 2]),
        lat_or=float(latitude[latitude.shape[0] // 2, latitude.shape[1] // 2]),
        ellps="WGS84",
    )
    x_enu, y_enu, z_enu = hray.transform.ecef2enu(x_ecef, y_ecef, z_ecef, transformer)
    target_slice = (
        slice(y_start, y_start + target_ny),
        slice(x_start, x_start + target_nx),
    )
    target_lon = longitude[target_slice]
    target_lat = latitude[target_slice]
    vec_norm_ecef = hray.direction.surf_norm(target_lon, target_lat)
    vec_north_ecef = hray.direction.north_dir(
        x_ecef[target_slice], y_ecef[target_slice], z_ecef[target_slice], vec_norm_ecef, ellps="WGS84"
    )
    vec_norm_enu = hray.transform.ecef2enu_vector(vec_norm_ecef, transformer)
    vec_north_enu = hray.transform.ecef2enu_vector(vec_north_ecef, transformer)
    del vec_norm_ecef, vec_north_ecef

    vertices = hray.auxiliary.rearrange_pad_buffer(x_enu, y_enu, z_enu)
    target_x = x[x_start : x_start + target_nx]
    target_y_north_to_south = y[y_start : y_start + target_ny][::-1]
    horizon, azimuth = run_horayzon_v121(
        hray,
        vertices,
        elevation.shape,
        vec_norm_enu,
        vec_north_enu,
        y_start,
        x_start,
        target_x,
        target_y_north_to_south,
        search_distance_km,
        output.parent,
    )
    validate_horayzon_azimuths(azimuth)

    slope_slice = (
        slice(y_start - 1, y_start + target_ny + 1),
        slice(x_start - 1, x_start + target_nx + 1),
    )
    vec_tilt = tilted_surface_normals_v121(
        hray,
        x_enu[slope_slice],
        y_enu[slope_slice],
        z_enu[slope_slice],
        vec_north_enu,
        vec_norm_enu,
    )
    del x_ecef, y_ecef, z_ecef, vec_north_enu, vec_norm_enu
    del x_enu, y_enu, z_enu, vertices
    svf = hray.topo_param.sky_view_factor(azimuth, horizon, vec_tilt)
    slope = np.arccos(np.clip(vec_tilt[:, :, 2], -1.0, 1.0))
    aspect = np.pi / 2.0 - np.arctan2(vec_tilt[:, :, 1], vec_tilt[:, :, 0])
    aspect %= 2.0 * np.pi
    # HICAR expects zenith angle to the terrain horizon and treats a negative
    # terrain elevation as an unobstructed (90 degree) horizon.
    hlm = 90.0 - np.maximum(0.0, np.rad2deg(horizon))
    del horizon, vec_tilt

    # Restore HICAR's south-to-north y orientation.
    hlm = np.moveaxis(hlm[::-1], 2, 0).astype(np.float32)
    svf = svf[::-1].astype(np.float32)
    slope = slope[::-1].astype(np.float32)
    aspect = aspect[::-1].astype(np.float32)
    ranges = validate_arrays(hlm, svf, slope, aspect)

    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists() or Path(f"{output}.ready").exists():
        raise ValueError(f"refusing to overwrite geometry: {output}")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{output.name}.", suffix=".tmp", dir=output.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        with netCDF4.Dataset(temporary, "w", format="NETCDF4") as dataset:
            dataset.createDimension("azimuth", 90)
            dataset.createDimension("y", target_ny)
            dataset.createDimension("x", target_nx)
            azimuth_out = dataset.createVariable("azimuth", "f4", ("azimuth",))
            azimuth_out[:] = AZIMUTH_DEGREES
            azimuth_out.units = "degrees_clockwise_from_north"
            for name, values, dimensions, units, long_name in (
                ("hlm", hlm, ("azimuth", "y", "x"), "degrees", "zenith angle to topographic horizon; flat unobstructed horizon is 90 degrees"),
                ("svf", svf, ("y", "x"), "1", "sky view factor for isotropic radiation on the local slope"),
                ("slope_rad", slope, ("y", "x"), "radian", "terrain slope angle"),
                ("aspect_rad", aspect, ("y", "x"), "radian", "terrain slope aspect clockwise from north"),
            ):
                chunks = (1, min(128, target_ny), min(256, target_nx)) if len(dimensions) == 3 else (min(128, target_ny), min(256, target_nx))
                variable = dataset.createVariable(
                    name,
                    "f4",
                    dimensions,
                    zlib=True,
                    complevel=2,
                    shuffle=True,
                    chunksizes=chunks,
                )
                if len(dimensions) == 3:
                    for index in range(90):
                        variable[index] = values[index]
                else:
                    variable[:] = values
                variable.units = units
                variable.long_name = long_name
            dataset.Conventions = "CF-1.8"
            dataset.generator = "prepare_terrain_radiation_geometry.py"
            dataset.generator_version = "horayzon-curved-egm2008-v1"
            dataset.horayzon_version = getattr(hray, "__version__", "unknown")
            dataset.source_dem_sha256 = sha256(extended_dem)
            dataset.source_vertical_datum = "EGM2008 orthometric / REA-L mean-sea-level model terrain"
            dataset.ellipsoidal_conversion = "EPSG:9518 to EPSG:4979 using us_nga_egm08_25.tif"
            dataset.egm2008_grid_sha256 = EGM2008_GRID_SHA256
            dataset.horizon_convention = "hlm_zenith_angle_degrees_flat_90"
            dataset.search_distance_km = search_distance_km
            dataset.azimuth_sector_count = 90
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
    digest = publish_ready(output)
    return {"path": str(output.resolve()), "sha256": digest, "ranges": ranges}


def validate_geometry_reuse(geometry: Path, extended_dem: Path) -> dict:
    digest = require_ready(geometry)
    source_digest = sha256(extended_dem)
    with netCDF4.Dataset(extended_dem) as dataset:
        target_shape = (int(dataset.target_ny), int(dataset.target_nx))
    ranges: dict[str, list[float]] = {}
    with netCDF4.Dataset(geometry) as dataset:
        missing = sorted(
            {"azimuth", "hlm", "svf", "slope_rad", "aspect_rad"} - set(dataset.variables)
        )
        if missing:
            raise ValueError("reused geometry lacks variables: " + ", ".join(missing))
        if str(getattr(dataset, "source_dem_sha256", "")) != source_digest:
            raise ValueError("reused geometry was built from a different extended DEM")
        if str(getattr(dataset, "horizon_convention", "")) != "hlm_zenith_angle_degrees_flat_90":
            raise ValueError("reused geometry has the wrong horizon convention")
        azimuth = np.asarray(dataset.variables["azimuth"][:], dtype=np.float64)
        if not np.allclose(azimuth, AZIMUTH_DEGREES, atol=1.0e-5, rtol=0.0):
            raise ValueError("reused geometry has the wrong azimuth convention")
        expected_shapes = {
            "hlm": (90, *target_shape),
            "svf": target_shape,
            "slope_rad": target_shape,
            "aspect_rad": target_shape,
        }
        bounds = {
            "hlm": (0.0, 90.0),
            "svf": (0.0, 1.0),
            "slope_rad": (0.0, np.pi / 2.0),
            "aspect_rad": (0.0, 2.0 * np.pi),
        }
        for name, expected_shape in expected_shapes.items():
            variable = dataset.variables[name]
            if variable.shape != expected_shape:
                raise ValueError(f"reused geometry {name} shape is invalid")
            minimum = np.inf
            maximum = -np.inf
            slabs = (variable[index] for index in range(90)) if variable.ndim == 3 else (variable[:],)
            for slab in slabs:
                values = np.ma.asarray(slab).filled(np.nan)
                if not np.all(np.isfinite(values)):
                    raise ValueError(f"reused geometry {name} contains non-finite values")
                minimum = min(minimum, float(np.min(values)))
                maximum = max(maximum, float(np.max(values)))
            lower, upper = bounds[name]
            if minimum < lower - 1.0e-6 or maximum > upper + 1.0e-6:
                raise ValueError(f"reused geometry {name} range is invalid")
            ranges[name] = [minimum, maximum]
    return {
        "path": str(geometry.resolve()),
        "sha256": digest,
        "ranges": ranges,
        "reused": True,
        "validated_against_current_extended_dem": True,
    }


def validate_arrays(
    hlm: np.ndarray, svf: np.ndarray, slope: np.ndarray, aspect: np.ndarray
) -> dict[str, list[float]]:
    if svf.ndim != 2 or hlm.shape != (90, *svf.shape):
        raise ValueError("hlm must contain 90 azimuths on the target y,x grid")
    if slope.shape != svf.shape or aspect.shape != svf.shape:
        raise ValueError("svf, slope and aspect must have the same y,x shape")
    for name, values, lower, upper in (
        ("hlm", hlm, 0.0, 90.0),
        ("svf", svf, 0.0, 1.0),
        ("slope_rad", slope, 0.0, np.pi / 2.0),
        ("aspect_rad", aspect, 0.0, 2.0 * np.pi),
    ):
        if not np.all(np.isfinite(values)):
            raise ValueError(f"{name} contains non-finite values")
        minimum = float(np.min(values))
        maximum = float(np.max(values))
        if minimum < lower - 1.0e-6 or maximum > upper + 1.0e-6:
            raise ValueError(f"{name} range [{minimum}, {maximum}] is invalid")
    return {
        "hlm": [float(np.min(hlm)), float(np.max(hlm))],
        "svf": [float(np.min(svf)), float(np.max(svf))],
        "slope_rad": [float(np.min(slope)), float(np.max(slope))],
        "aspect_rad": [float(np.min(aspect)), float(np.max(aspect))],
    }


def buffered_copy(source: Path, target: Path) -> None:
    with source.open("rb") as source_stream, target.open("wb") as target_stream:
        shutil.copyfileobj(source_stream, target_stream, length=8 * 1024 * 1024)
        target_stream.flush()
        os.fsync(target_stream.fileno())


def merge_static(base_static: Path, geometry: Path, output: Path) -> dict:
    with netCDF4.Dataset(base_static) as dataset:
        target_shape = dataset.variables["topo"].shape
    with netCDF4.Dataset(geometry) as dataset:
        if dataset.variables["hlm"].shape != (90, *target_shape):
            raise ValueError("geometry does not match the base static grid")
        if str(dataset.horizon_convention) != "hlm_zenith_angle_degrees_flat_90":
            raise ValueError("geometry horizon convention is unsupported")
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists() or Path(f"{output}.ready").exists():
        raise ValueError(f"refusing to overwrite terrain-radiation static: {output}")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{output.name}.", suffix=".tmp", dir=output.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        buffered_copy(base_static, temporary)
        if sha256(temporary) != sha256(base_static):
            raise ValueError("buffered base-static copy is not byte-identical")
        with netCDF4.Dataset(temporary, "a") as target, netCDF4.Dataset(geometry) as source:
            existing = sorted({"azimuth", "hlm", "svf", "slope_rad", "aspect_rad"} & set(target.variables))
            if existing:
                raise ValueError("base static already contains terrain-radiation fields: " + ", ".join(existing))
            target.createDimension("azimuth", 90)
            azimuth = target.createVariable("azimuth", "f4", ("azimuth",))
            azimuth[:] = source.variables["azimuth"][:]
            azimuth.setncatts({name: source.variables["azimuth"].getncattr(name) for name in source.variables["azimuth"].ncattrs()})
            for name in ("hlm", "svf", "slope_rad", "aspect_rad"):
                source_variable = source.variables[name]
                y, x = target_shape
                horizontal_chunks = (min(128, y), min(256, x))
                chunks = (1, *horizontal_chunks) if source_variable.ndim == 3 else horizontal_chunks
                target_variable = target.createVariable(
                    name,
                    "f4",
                    source_variable.dimensions,
                    zlib=True,
                    complevel=2,
                    shuffle=True,
                    chunksizes=chunks,
                )
                if source_variable.ndim == 3:
                    for index in range(90):
                        target_variable[index] = source_variable[index]
                else:
                    target_variable[:] = source_variable[:]
                target_variable.setncatts({attribute: source_variable.getncattr(attribute) for attribute in source_variable.ncattrs()})
            target.terrain_radiation_geometry_sha256 = sha256(geometry)
            target.terrain_radiation_horizon_convention = source.horizon_convention
            target.terrain_radiation_search_distance_km = source.search_distance_km
            target.terrain_radiation_source_dem_sha256 = source.source_dem_sha256
            target.terrain_radiation_vertical_datum = source.source_vertical_datum
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
    digest = publish_ready(output)
    return {"path": str(output.resolve()), "sha256": digest, "size_bytes": output.stat().st_size}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-dx", type=int, choices=(50, 100, 200, 250, 500, 1000), default=200)
    parser.add_argument("--base-static", required=True, type=Path)
    parser.add_argument("--driving-topography", required=True, type=Path)
    parser.add_argument("--extended-dem", required=True, type=Path)
    parser.add_argument("--geometry", required=True, type=Path)
    parser.add_argument("--output-static", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--egm2008-grid", required=True, type=Path)
    parser.add_argument("--search-distance-km", type=float, default=20.0)
    parser.add_argument("--driving-variable", default="HSURF")
    parser.add_argument("--driving-latitude-variable", default="lat")
    parser.add_argument("--driving-longitude-variable", default="lon")
    parser.add_argument("--max-edge-mismatch-m", type=float, default=1.0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    for path, label in (
        (args.base_static, "base static"),
        (args.driving_topography, "driving topography"),
        (args.egm2008_grid, "EGM2008 grid"),
    ):
        if not path.is_file():
            raise SystemExit(f"missing {label}: {path}")
    try:
        if args.extended_dem.is_file() and Path(f"{args.extended_dem}.ready").is_file():
            extended = validate_extended_dem_reuse(
                args.extended_dem,
                args.base_static,
                args.driving_topography,
                args.search_distance_km,
                args.max_edge_mismatch_m,
                args.expected_dx,
            )
        else:
            extended = prepare_extended_dem(
                args.base_static,
                args.driving_topography,
                args.extended_dem,
                args.search_distance_km,
                args.driving_variable,
                args.driving_latitude_variable,
                args.driving_longitude_variable,
                args.max_edge_mismatch_m,
                args.expected_dx,
            )
        if args.geometry.is_file() and Path(f"{args.geometry}.ready").is_file():
            geometry = validate_geometry_reuse(args.geometry, args.extended_dem)
        else:
            geometry = compute_geometry(args.extended_dem, args.geometry, args.egm2008_grid, args.expected_dx)
        final_static = merge_static(args.base_static, args.geometry, args.output_static)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    report = {
        "schema": "icon-hicar-terrain-radiation-geometry-v1",
        "base_static": {"path": str(args.base_static.resolve()), "sha256": sha256(args.base_static)},
        "driving_topography": {
            "path": str(args.driving_topography.resolve()),
            "sha256": sha256(args.driving_topography),
        },
        "egm2008_grid": {"path": str(args.egm2008_grid.resolve()), "sha256": sha256(args.egm2008_grid)},
        "extended_dem": extended,
        "geometry": geometry,
        "output_static": final_static,
    }
    atomic_json(args.report, report)
    publish_ready(args.report)
    print(json.dumps(report["output_static"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
