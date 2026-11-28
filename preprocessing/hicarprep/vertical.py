"""Terrain-aware vertical reconstruction and hydrostatic target-column balance."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from .rotation import earth_to_grid_wind


GRAVITY = 9.80665
RD = 287.05
RV_OVER_RD_MINUS_ONE = 0.608
LogPressureIntegrator = Callable[[np.ndarray, np.ndarray, int, float, np.ndarray], None]


@dataclass(frozen=True)
class ColumnDiagnostics:
    terrain_difference_m: float
    terrain_case: str
    anchor_height_m: float
    below_source_level_count: int
    buried_source_level_count: int


@dataclass(frozen=True)
class ColumnRemapPlan:
    """Geometry-only decisions reused when reconstructing one target column.

    ICON and HICAR vertical geometry are invariant across forcing records.  A
    plan therefore removes repeated height construction, terrain pruning,
    interpolation searches, and hydrostatic-anchor searches from the hourly
    reconstruction path.  Callers must keep one plan bound to the column from
    which it was built.  Do not retain one Python object for every national-
    domain column; use it ephemerally or only within a bounded tile.
    """

    source_z_m: np.ndarray
    target_z_m: np.ndarray
    usable_start: int
    lower_index: np.ndarray
    upper_index: np.ndarray
    fraction: np.ndarray
    below_usable_source: np.ndarray
    anchor_target_index: int
    anchor_source_lower: int
    anchor_source_upper: int
    anchor_source_fraction: float
    source_surface_m: float
    target_surface_m: float
    terrain_case: str
    below_source_level_count: int
    buried_source_level_count: int


def _readonly_float64(values: np.ndarray) -> np.ndarray:
    result = np.asarray(values, dtype=np.float64)
    result.setflags(write=False)
    return result


def _readonly_int64(values: np.ndarray) -> np.ndarray:
    result = np.asarray(values, dtype=np.int64)
    result.setflags(write=False)
    return result


def _readonly_bool(values: np.ndarray) -> np.ndarray:
    result = np.asarray(values, dtype=bool)
    result.setflags(write=False)
    return result


def _target_mass_heights(hhl: np.ndarray, hfl: np.ndarray | None) -> np.ndarray:
    if hfl is None:
        return 0.5 * (hhl[:-1] + hhl[1:])
    result = np.asarray(hfl, dtype=np.float64)
    if result.shape != hhl[:-1].shape or not np.isfinite(result).all():
        raise ValueError("target HFL must be finite and match the HHL layer shape")
    if np.any((result <= hhl[:-1]) | (result >= hhl[1:])):
        raise ValueError("every HFL level must lie strictly between its HHL interfaces")
    return result


def build_column_remap_plan(
    *,
    source_hhl_m: np.ndarray,
    target_hhl_m: np.ndarray,
    target_hfl_m: np.ndarray | None = None,
) -> ColumnRemapPlan:
    """Precompute invariant interpolation and pressure-anchor geometry."""
    source_hhl = np.asarray(source_hhl_m, dtype=np.float64)
    target_hhl = np.asarray(target_hhl_m, dtype=np.float64)
    if source_hhl.ndim != 1 or target_hhl.ndim != 1:
        raise ValueError("source and target HHL columns must be one-dimensional")
    if source_hhl.size < 3 or target_hhl.size < 2:
        raise ValueError("source and target HHL columns contain too few levels")
    if not np.isfinite(source_hhl).all() or not np.isfinite(target_hhl).all():
        raise ValueError("source and target HHL columns must be finite")
    if np.any(np.diff(source_hhl) <= 0.0) or np.any(np.diff(target_hhl) <= 0.0):
        raise ValueError("source and target HHL must be bottom-to-top and strictly increasing")

    source_z = 0.5 * (source_hhl[:-1] + source_hhl[1:])
    target_z = _target_mass_heights(target_hhl, target_hfl_m)
    if target_z[-1] > source_z[-1] + 1.0e-6:
        raise ValueError("target model top is above the usable source model top")

    source_surface = float(source_hhl[0])
    target_surface = float(target_hhl[0])
    delta = target_surface - source_surface
    terrain_case = "higher" if delta > 1.0 else "lower" if delta < -1.0 else "matched"
    usable_start = (
        int(np.searchsorted(source_z, target_surface, side="right"))
        if terrain_case == "higher"
        else 0
    )
    if source_z.size - usable_start < 2:
        raise ValueError("fewer than two source levels survive above target terrain")
    profile_z = source_z[usable_start:]

    upper = np.searchsorted(profile_z, target_z, side="right")
    upper = np.clip(upper, 1, profile_z.size - 1)
    lower = upper - 1
    fraction = (target_z - profile_z[lower]) / (profile_z[upper] - profile_z[lower])
    below = target_z < profile_z[0]

    common_bottom = max(source_surface, target_surface)
    candidates = np.flatnonzero(
        (target_z >= common_bottom) & (target_z >= source_z[0]) & (target_z <= source_z[-1])
    )
    if candidates.size == 0:
        raise ValueError("source and target columns have no hydrostatic overlap anchor")
    anchor_target_index = int(candidates[0])
    anchor_z = target_z[anchor_target_index]
    anchor_upper = int(np.searchsorted(source_z, anchor_z, side="right"))
    anchor_upper = min(max(anchor_upper, 1), source_z.size - 1)
    anchor_lower = anchor_upper - 1
    anchor_fraction = float(
        (anchor_z - source_z[anchor_lower]) / (source_z[anchor_upper] - source_z[anchor_lower])
    )

    return ColumnRemapPlan(
        source_z_m=_readonly_float64(source_z),
        target_z_m=_readonly_float64(target_z),
        usable_start=usable_start,
        lower_index=_readonly_int64(lower),
        upper_index=_readonly_int64(upper),
        fraction=_readonly_float64(fraction),
        below_usable_source=_readonly_bool(below),
        anchor_target_index=anchor_target_index,
        anchor_source_lower=anchor_lower,
        anchor_source_upper=anchor_upper,
        anchor_source_fraction=anchor_fraction,
        source_surface_m=source_surface,
        target_surface_m=target_surface,
        terrain_case=terrain_case,
        below_source_level_count=int(np.sum(target_z < source_z[0])),
        buried_source_level_count=usable_start,
    )


def _blend_function(distance: np.ndarray, transition_distance: float) -> np.ndarray:
    """Blahak (2010) compact smooth transition used by int2lm."""
    if transition_distance <= 0.0:
        raise ValueError("transition distance must be positive")
    clipped = np.clip(
        np.asarray(distance, dtype=np.float64), -transition_distance, transition_distance
    )
    c = 3.0 * transition_distance
    return (9.0 * c * c * clipped + 27.0 * clipped**3) / (c**3 + 27.0 * c * clipped**2)


def adjust_vertical_velocity(
    *,
    target_hhl_m: np.ndarray,
    interpolated_w_ms: np.ndarray,
    u_ms: np.ndarray,
    v_ms: np.ndarray,
    grid_sintheta: np.ndarray,
    grid_costheta: np.ndarray,
    x_m: np.ndarray,
    y_m: np.ndarray,
    blend_depth_m: float = 4_000.0,
    target_hfl_m: np.ndarray | None = None,
) -> np.ndarray:
    """Blend W toward ``u_grid dh/dx + v_grid dh/dy`` and quiet the top.

    This follows int2lm's terrain-following blend and ICON's explicit top
    boundary damping. Input U/V remain earth-relative in the serialized
    forcing; only this slope dot product uses HICAR-compatible grid components.
    Arrays use HICAR's bottom-to-top vertical ordering.
    """
    hhl = np.asarray(target_hhl_m, dtype=np.float64)
    w = np.asarray(interpolated_w_ms, dtype=np.float64).copy()
    u = np.asarray(u_ms, dtype=np.float64)
    v = np.asarray(v_ms, dtype=np.float64)
    x = np.asarray(x_m, dtype=np.float64)
    y = np.asarray(y_m, dtype=np.float64)
    if hhl.shape != w.shape or hhl.shape[0] != u.shape[0] + 1 or u.shape != v.shape:
        raise ValueError("W/HHL interfaces and U/V mass levels are inconsistent")
    if hhl.shape[1:] != u.shape[1:] or hhl.shape[1:] != (y.size, x.size):
        raise ValueError("target coordinate sizes do not match atmospheric fields")
    if x.size < 2 or y.size < 2 or np.any(np.diff(x) <= 0.0) or np.any(np.diff(y) <= 0.0):
        raise ValueError("terrain-W adjustment requires increasing x/y coordinates")

    u_grid, v_grid = earth_to_grid_wind(u, v, grid_sintheta, grid_costheta)
    mass_z = _target_mass_heights(hhl, target_hfl_m)
    u_interface = np.empty_like(hhl)
    v_interface = np.empty_like(hhl)
    u_interface[0], u_interface[-1] = u_grid[0], u_grid[-1]
    v_interface[0], v_interface[-1] = v_grid[0], v_grid[-1]
    fraction = (hhl[1:-1] - mass_z[:-1]) / (mass_z[1:] - mass_z[:-1])
    u_interface[1:-1] = u_grid[:-1] + fraction * (u_grid[1:] - u_grid[:-1])
    v_interface[1:-1] = v_grid[:-1] + fraction * (v_grid[1:] - v_grid[:-1])

    w_terrain = np.empty_like(hhl)
    edge_order = 2 if min(x.size, y.size) >= 3 else 1
    for level in range(hhl.shape[0]):
        dzdy, dzdx = np.gradient(hhl[level], y, x, edge_order=edge_order)
        w_terrain[level] = u_interface[level] * dzdx + v_interface[level] * dzdy
    agl = hhl - hhl[0]
    external_fraction = _blend_function(agl, blend_depth_m)
    w = external_fraction * w + (1.0 - external_fraction) * w_terrain
    w[0] = w_terrain[0]
    w[-1] = 0.0
    if w.shape[0] >= 3:
        w[-2] *= 0.33
    if w.shape[0] >= 4:
        w[-3] *= 0.66
    return w


def interpolate_interface_w_to_hfl(
    *,
    target_hhl_m: np.ndarray,
    target_hfl_m: np.ndarray,
    interface_w_ms: np.ndarray,
) -> np.ndarray:
    """Interpolate terrain-adjusted interface W to authoritative HFL heights."""
    hhl = np.asarray(target_hhl_m, dtype=np.float64)
    hfl = np.asarray(target_hfl_m, dtype=np.float64)
    w = np.asarray(interface_w_ms, dtype=np.float64)
    if hhl.shape != w.shape or hfl.shape != (hhl.shape[0] - 1, *hhl.shape[1:]):
        raise ValueError("W/HHL interfaces and HFL mass levels are inconsistent")
    if hhl.ndim != 3 or not np.isfinite(hfl).all():
        raise ValueError("target W interpolation requires finite three-dimensional geometry")
    if np.any((hfl <= hhl[:-1]) | (hfl >= hhl[1:])):
        raise ValueError("every HFL level must lie strictly between its HHL interfaces")
    layer_fraction = (hfl - hhl[:-1]) / (hhl[1:] - hhl[:-1])
    return w[:-1] + layer_fraction * (w[1:] - w[:-1])


def _saturation_vapor_pressure(temperature_k: np.ndarray) -> np.ndarray:
    tc = temperature_k - 273.15
    return 610.94 * np.exp(17.625 * tc / (tc + 243.04))


def _specific_humidity_at_saturation(
    vapor_pressure: np.ndarray, pressure_pa: np.ndarray
) -> np.ndarray:
    vapor_pressure = np.minimum(vapor_pressure, 0.99 * pressure_pa)
    epsilon = 0.622
    return (
        epsilon * vapor_pressure / np.maximum(pressure_pa - (1.0 - epsilon) * vapor_pressure, 1.0)
    )


def saturation_specific_humidity(temperature_k: np.ndarray, pressure_pa: np.ndarray) -> np.ndarray:
    """Liquid-water saturation specific humidity with safe pressure bounds."""
    return _specific_humidity_at_saturation(
        _saturation_vapor_pressure(np.asarray(temperature_k, dtype=np.float64)),
        np.asarray(pressure_pa, dtype=np.float64),
    )


def _ordered_profile(z: np.ndarray, value: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    z = np.asarray(z, dtype=np.float64)
    value = np.asarray(value, dtype=np.float64)
    if z.ndim != 1 or value.shape != z.shape:
        raise ValueError("each source profile must be one-dimensional and shape-compatible")
    order = np.argsort(z)
    z = z[order]
    value = value[order]
    if not np.isfinite(z).all() or not np.isfinite(value).all() or np.any(np.diff(z) <= 0.0):
        raise ValueError("source profile must be finite and strictly ordered in height")
    return z, value


def interpolate_height_profile(
    source_z: np.ndarray,
    source_value: np.ndarray,
    target_z: np.ndarray,
    *,
    lower_gradient_bounds: tuple[float, float] | None = None,
    nonnegative: bool = False,
    monotone: bool = True,
) -> np.ndarray:
    """Interpolate in geometric height with explicit bounded valley extrapolation."""
    source_z, source_value = _ordered_profile(source_z, source_value)
    target_z = np.asarray(target_z, dtype=np.float64)
    if not np.isfinite(target_z).all() or np.any(np.diff(target_z) <= 0.0):
        raise ValueError("target profile must be finite and strictly ordered in height")
    if target_z[-1] > source_z[-1] + 1.0e-6:
        raise ValueError(f"target top {target_z[-1]:.3f} m exceeds source top {source_z[-1]:.3f} m")
    return _interpolate_ordered_height_profile(
        source_z,
        source_value,
        target_z,
        lower_gradient_bounds=lower_gradient_bounds,
        nonnegative=nonnegative,
        monotone=monotone,
    )


def _interpolate_ordered_height_profile(
    source_z: np.ndarray,
    source_value: np.ndarray,
    target_z: np.ndarray,
    *,
    lower_gradient_bounds: tuple[float, float] | None = None,
    nonnegative: bool = False,
    monotone: bool = True,
) -> np.ndarray:
    """Interpolate profiles already validated as finite and increasing."""
    result = np.interp(target_z, source_z, source_value)
    below = target_z < source_z[0]
    if np.any(below):
        gradient = (source_value[1] - source_value[0]) / (source_z[1] - source_z[0])
        if lower_gradient_bounds is not None:
            gradient = float(np.clip(gradient, *lower_gradient_bounds))
        result[below] = source_value[0] + gradient * (target_z[below] - source_z[0])
    if monotone:
        result = np.clip(result, np.min(source_value), np.max(source_value))
    if nonnegative:
        result = np.maximum(result, 0.0)
    return result


def _interpolate_with_column_plan(
    plan: ColumnRemapPlan,
    source_value: np.ndarray,
    *,
    lower_gradient_bounds: tuple[float, float] | None = None,
    nonnegative: bool = False,
) -> np.ndarray:
    """Apply the interpolation decisions cached in ``plan`` to one field."""
    value = np.asarray(source_value, dtype=np.float64)[plan.usable_start :]
    result = value[plan.lower_index] + plan.fraction * (
        value[plan.upper_index] - value[plan.lower_index]
    )
    if np.any(plan.below_usable_source):
        source_z = plan.source_z_m[plan.usable_start :]
        gradient = (value[1] - value[0]) / (source_z[1] - source_z[0])
        if lower_gradient_bounds is not None:
            gradient = float(np.clip(gradient, *lower_gradient_bounds))
        below = plan.below_usable_source
        result[below] = value[0] + gradient * (plan.target_z_m[below] - source_z[0])
    result = np.clip(result, np.min(value), np.max(value))
    if nonnegative:
        result = np.maximum(result, 0.0)
    return result


def _integrate_log_pressure(
    target_z: np.ndarray,
    virtual_temperature: np.ndarray,
    anchor: int,
    anchor_log_pressure: float,
    logp: np.ndarray,
) -> None:
    """Integrate both ways from the anchor in the prescribed level order."""
    logp[anchor] = anchor_log_pressure
    for level in range(anchor + 1, logp.size):
        tv_mid = 0.5 * (virtual_temperature[level - 1] + virtual_temperature[level])
        logp[level] = logp[level - 1] - GRAVITY * (
            target_z[level] - target_z[level - 1]
        ) / (RD * tv_mid)
    for level in range(anchor - 1, -1, -1):
        tv_mid = 0.5 * (virtual_temperature[level + 1] + virtual_temperature[level])
        logp[level] = logp[level + 1] + GRAVITY * (
            target_z[level + 1] - target_z[level]
        ) / (RD * tv_mid)


def _hydrostatic_pressure_with_plan(
    plan: ColumnRemapPlan,
    temperature_k: np.ndarray,
    qv: np.ndarray,
    *,
    anchor_pressure_pa: float,
    condensate: np.ndarray,
    integrate_log_pressure: LogPressureIntegrator,
) -> np.ndarray:
    """Integrate from the target-level anchor already selected by ``plan``."""
    virtual_temperature = temperature_k * (1.0 + RV_OVER_RD_MINUS_ONE * qv - condensate)
    logp = np.empty_like(plan.target_z_m)
    integrate_log_pressure(
        plan.target_z_m, virtual_temperature, plan.anchor_target_index,
        np.log(anchor_pressure_pa), logp,
    )
    return np.exp(logp)


def hydrostatic_pressure(
    target_z: np.ndarray,
    temperature_k: np.ndarray,
    qv: np.ndarray,
    *,
    anchor_height_m: float,
    anchor_pressure_pa: float,
    condensate: np.ndarray | None = None,
) -> np.ndarray:
    """Integrate pressure both ways from an overlap anchor on target thermodynamics."""
    target_z = np.asarray(target_z, dtype=np.float64)
    temperature_k = np.asarray(temperature_k, dtype=np.float64)
    qv = np.asarray(qv, dtype=np.float64)
    condensate = (
        np.zeros_like(qv) if condensate is None else np.asarray(condensate, dtype=np.float64)
    )
    if not (target_z.shape == temperature_k.shape == qv.shape == condensate.shape):
        raise ValueError("target z, temperature, humidity, and condensate must have the same shape")
    if np.any(condensate < 0.0):
        raise ValueError("condensate loading must be nonnegative")
    if np.any(np.diff(target_z) <= 0.0) or anchor_pressure_pa <= 0.0:
        raise ValueError("invalid hydrostatic integration coordinate or anchor pressure")
    if anchor_height_m < target_z[0] or anchor_height_m > target_z[-1]:
        raise ValueError("hydrostatic anchor must lie within the target mass-level range")
    virtual_temperature = temperature_k * (1.0 + RV_OVER_RD_MINUS_ONE * qv - condensate)
    anchor_tv = np.interp(anchor_height_m, target_z, virtual_temperature)
    insert = int(np.searchsorted(target_z, anchor_height_m))
    if insert < target_z.size and np.isclose(target_z[insert], anchor_height_m):
        z = target_z.copy()
        tv = virtual_temperature
        anchor_index = insert
        target_indices = np.arange(target_z.size)
    else:
        z = np.insert(target_z, insert, anchor_height_m)
        tv = np.insert(virtual_temperature, insert, anchor_tv)
        anchor_index = insert
        target_indices = np.delete(np.arange(z.size), insert)
    logp = np.empty_like(z)
    logp[anchor_index] = np.log(anchor_pressure_pa)
    for level in range(anchor_index + 1, z.size):
        tv_mid = 0.5 * (tv[level - 1] + tv[level])
        logp[level] = logp[level - 1] - GRAVITY * (z[level] - z[level - 1]) / (RD * tv_mid)
    for level in range(anchor_index - 1, -1, -1):
        tv_mid = 0.5 * (tv[level + 1] + tv[level])
        logp[level] = logp[level + 1] + GRAVITY * (z[level + 1] - z[level]) / (RD * tv_mid)
    return np.exp(logp[target_indices])


def hydrostatic_residual(
    height_m: np.ndarray,
    pressure_pa: np.ndarray,
    temperature_k: np.ndarray,
    qv: np.ndarray,
    condensate: np.ndarray | None = None,
) -> np.ndarray:
    condensate = 0.0 if condensate is None else np.asarray(condensate)
    tv = np.asarray(temperature_k) * (1.0 + RV_OVER_RD_MINUS_ONE * np.asarray(qv) - condensate)
    expected = -GRAVITY * np.diff(height_m) / (RD * 0.5 * (tv[:-1] + tv[1:]))
    return np.diff(np.log(pressure_pa)) - expected


def reconstruct_column_state(
    *,
    source_hhl_m: np.ndarray,
    target_hhl_m: np.ndarray,
    temperature_k: np.ndarray,
    pressure_pa: np.ndarray,
    qv: np.ndarray,
    u_ms: np.ndarray,
    v_ms: np.ndarray,
    hydrometeors: dict[str, np.ndarray] | None = None,
    target_hfl_m: np.ndarray | None = None,
    include_derived_fields: bool = True,
) -> tuple[dict[str, np.ndarray], ColumnDiagnostics]:
    """Transform one horizontally remapped ICON column to final HICAR geometry."""
    source_hhl_m = np.asarray(source_hhl_m, dtype=np.float64)
    target_hhl_m = np.asarray(target_hhl_m, dtype=np.float64)
    if np.any(np.diff(source_hhl_m) <= 0.0) or np.any(np.diff(target_hhl_m) <= 0.0):
        raise ValueError("source and target HHL must be bottom-to-top and strictly increasing")
    source_z = 0.5 * (source_hhl_m[:-1] + source_hhl_m[1:])
    target_z = _target_mass_heights(target_hhl_m, target_hfl_m)
    fields = (temperature_k, pressure_pa, qv, u_ms, v_ms)
    if any(np.asarray(field).shape != source_z.shape for field in fields):
        raise ValueError("source full-level fields must match source HHL")
    if not all(np.isfinite(np.asarray(field)).all() for field in fields):
        raise ValueError("source column contains non-finite atmospheric values")
    if np.any(np.asarray(temperature_k) <= 100.0) or np.any(np.asarray(pressure_pa) <= 0.0):
        raise ValueError("source temperature or pressure is outside its physical domain")
    if np.any(np.asarray(qv) < 0.0):
        raise ValueError("source water-vapor mixing ratio is negative")
    if target_z[-1] > source_z[-1] + 1.0e-6:
        raise ValueError("target model top is above the usable source model top")

    source_surface = float(source_hhl_m[0])
    target_surface = float(target_hhl_m[0])
    delta = target_surface - source_surface
    terrain_case = "higher" if delta > 1.0 else "lower" if delta < -1.0 else "matched"
    # For a target mountain, do not let source boundary-layer points buried
    # below the new surface influence the reconstructed atmosphere. int2lm
    # performs a more elaborate PBL shrink; pruning plus bounded continuation
    # is the deliberately conservative linear counterpart used here.
    if terrain_case == "higher":
        usable = source_z > target_surface
        if np.count_nonzero(usable) < 2:
            raise ValueError("fewer than two source levels survive above target terrain")
    else:
        usable = np.ones(source_z.shape, dtype=bool)
    profile_z = source_z[usable]
    target_t = _interpolate_ordered_height_profile(
        profile_z,
        np.asarray(temperature_k)[usable],
        target_z,
        lower_gradient_bounds=(-0.012, 0.003),
    )
    target_u = _interpolate_ordered_height_profile(
        profile_z, np.asarray(u_ms)[usable], target_z, lower_gradient_bounds=(-0.02, 0.02)
    )
    target_v = _interpolate_ordered_height_profile(
        profile_z, np.asarray(v_ms)[usable], target_z, lower_gradient_bounds=(-0.02, 0.02)
    )

    log_pressure = np.log(np.asarray(pressure_pa))
    provisional_p = np.exp(
        _interpolate_ordered_height_profile(
            profile_z, log_pressure[usable], target_z, monotone=True
        )
    )
    source_hydrometeors: dict[str, np.ndarray] = {}
    for name, profile in (hydrometeors or {}).items():
        normalized = np.asarray(profile, dtype=np.float64)
        if normalized.shape != source_z.shape or not np.isfinite(normalized).all():
            raise ValueError(f"{name}: source hydrometeor profile is invalid")
        if np.any(normalized < 0.0):
            raise ValueError(f"{name}: source hydrometeor profile is negative")
        source_hydrometeors[name] = normalized

    has_qc = "QC" in source_hydrometeors
    source_qc = source_hydrometeors.get("QC", np.zeros_like(np.asarray(qv)))
    # int2lm's generalized RH transports total non-ice cloud water through the
    # terrain transform and splits it against saturation only after pressure is
    # reconstructed. This avoids independently interpolating QV and QC.
    source_rh = (np.asarray(qv) + source_qc) / np.maximum(
        saturation_specific_humidity(np.asarray(temperature_k), np.asarray(pressure_pa)),
        1.0e-12,
    )
    source_rh = np.clip(source_rh, 0.0, float(np.max(source_rh)) if has_qc else 1.0)
    target_rh = _interpolate_ordered_height_profile(
        profile_z, source_rh[usable], target_z, lower_gradient_bounds=(0.0, 0.0)
    )
    target_other_hydrometeors = {
        name: _interpolate_ordered_height_profile(
            profile_z,
            profile[usable],
            target_z,
            lower_gradient_bounds=(0.0, 0.0),
            nonnegative=True,
        )
        for name, profile in source_hydrometeors.items()
        if name != "QC"
    }
    target_qsat = saturation_specific_humidity(target_t, provisional_p)
    target_qv = np.minimum(target_rh, 1.0) * target_qsat
    target_qc = (
        np.maximum(target_rh - 1.0, 0.0) * target_qsat if has_qc else np.zeros_like(target_qv)
    )

    common_bottom = max(source_surface, target_surface)
    candidates = np.flatnonzero(
        (target_z >= common_bottom) & (target_z >= source_z[0]) & (target_z <= source_z[-1])
    )
    if candidates.size == 0:
        raise ValueError("source and target columns have no hydrostatic overlap anchor")
    target_anchor_index = int(candidates[0])
    anchor_z = float(target_z[target_anchor_index])
    anchor_p = float(np.exp(np.interp(anchor_z, source_z, log_pressure)))
    target_p = provisional_p
    for _ in range(8):
        target_qsat = saturation_specific_humidity(target_t, target_p)
        updated_qv = np.minimum(target_rh, 1.0) * target_qsat
        updated_qc = (
            np.maximum(target_rh - 1.0, 0.0) * target_qsat if has_qc else np.zeros_like(updated_qv)
        )
        condensate = updated_qc + sum(
            target_other_hydrometeors.values(), start=np.zeros_like(updated_qc)
        )
        updated_p = hydrostatic_pressure(
            target_z,
            target_t,
            updated_qv,
            anchor_height_m=anchor_z,
            anchor_pressure_pa=anchor_p,
            condensate=condensate,
        )
        converged = np.allclose(updated_p, target_p, rtol=1.0e-10, atol=1.0e-5)
        target_qv, target_qc, target_p = updated_qv, updated_qc, updated_p
        if converged:
            break

    result = {"T": target_t, "P": target_p, "QV": target_qv, "U": target_u, "V": target_v}
    if has_qc:
        result["QC"] = target_qc
    result.update(target_other_hydrometeors)
    if include_derived_fields:
        result["THETA"] = target_t * np.power(100_000.0 / target_p, RD / 1004.5)
        condensate = target_qc + sum(
            target_other_hydrometeors.values(), start=np.zeros_like(target_qv)
        )
        result["RHO"] = target_p / (
            RD * target_t * (1.0 + RV_OVER_RD_MINUS_ONE * target_qv - condensate)
        )
    diagnostics = ColumnDiagnostics(
        terrain_difference_m=delta,
        terrain_case=terrain_case,
        anchor_height_m=anchor_z,
        below_source_level_count=int(np.sum(target_z < source_z[0])),
        buried_source_level_count=int(np.sum(~usable)),
    )
    return result, diagnostics


@dataclass
class _PreparedColumn:
    temperature: np.ndarray
    provisional_pressure: np.ndarray
    u: np.ndarray
    v: np.ndarray
    relative_humidity: np.ndarray
    other_hydrometeors: dict[str, np.ndarray]
    has_qc: bool
    anchor_pressure: float

    def pressure_terms(self) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        zero = np.zeros_like(self.relative_humidity)
        return (
            _saturation_vapor_pressure(self.temperature),
            np.minimum(self.relative_humidity, 1.0),
            np.maximum(self.relative_humidity - 1.0, 0.0) if self.has_qc else zero,
            sum(self.other_hydrometeors.values(), start=zero),
        )

    def state(
        self,
        pressure: np.ndarray,
        vapor: np.ndarray,
        cloud: np.ndarray,
        condensate: np.ndarray,
        *,
        include_derived_fields: bool,
    ) -> dict[str, np.ndarray]:
        result = {"T": self.temperature, "P": pressure, "QV": vapor, "U": self.u, "V": self.v}
        if self.has_qc:
            result["QC"] = cloud
        result.update(self.other_hydrometeors)
        if include_derived_fields:
            result["THETA"] = self.temperature * np.power(100_000.0 / pressure, RD / 1004.5)
            result["RHO"] = pressure / (
                RD * self.temperature * (1.0 + RV_OVER_RD_MINUS_ONE * vapor - condensate)
            )
        return result


def _planned_column_diagnostics(plan: ColumnRemapPlan) -> ColumnDiagnostics:
    return ColumnDiagnostics(
        terrain_difference_m=plan.target_surface_m - plan.source_surface_m,
        terrain_case=plan.terrain_case,
        anchor_height_m=float(plan.target_z_m[plan.anchor_target_index]),
        below_source_level_count=plan.below_source_level_count,
        buried_source_level_count=plan.buried_source_level_count,
    )


def _prepare_column_state(
    *,
    plan: ColumnRemapPlan,
    temperature_k: np.ndarray,
    pressure_pa: np.ndarray,
    qv: np.ndarray,
    u_ms: np.ndarray,
    v_ms: np.ndarray,
    hydrometeors: dict[str, np.ndarray] | None = None,
    validate_fields: bool = True,
) -> _PreparedColumn:
    """Interpolate profiles and choose the pressure anchor before solving."""
    temperature = np.asarray(temperature_k, dtype=np.float64)
    pressure = np.asarray(pressure_pa, dtype=np.float64)
    vapor = np.asarray(qv, dtype=np.float64)
    u = np.asarray(u_ms, dtype=np.float64)
    v = np.asarray(v_ms, dtype=np.float64)
    fields = (temperature, pressure, vapor, u, v)
    if any(field.shape != plan.source_z_m.shape for field in fields):
        raise ValueError("source full-level fields must match planned source HHL")
    if validate_fields:
        if not all(np.isfinite(field).all() for field in fields):
            raise ValueError("source column contains non-finite atmospheric values")
        if np.any(temperature <= 100.0) or np.any(pressure <= 0.0):
            raise ValueError("source temperature or pressure is outside its physical domain")
        if np.any(vapor < 0.0):
            raise ValueError("source water-vapor mixing ratio is negative")

    target_t = _interpolate_with_column_plan(
        plan, temperature, lower_gradient_bounds=(-0.012, 0.003)
    )
    target_u = _interpolate_with_column_plan(plan, u, lower_gradient_bounds=(-0.02, 0.02))
    target_v = _interpolate_with_column_plan(plan, v, lower_gradient_bounds=(-0.02, 0.02))
    log_pressure = np.log(pressure)
    provisional_p = np.exp(_interpolate_with_column_plan(plan, log_pressure))

    source_hydrometeors: dict[str, np.ndarray] = {}
    for name, profile in (hydrometeors or {}).items():
        normalized = np.asarray(profile, dtype=np.float64)
        if normalized.shape != plan.source_z_m.shape:
            raise ValueError(f"{name}: source hydrometeor profile is invalid")
        if validate_fields and (not np.isfinite(normalized).all() or np.any(normalized < 0.0)):
            raise ValueError(f"{name}: source hydrometeor profile is invalid")
        source_hydrometeors[name] = normalized

    has_qc = "QC" in source_hydrometeors
    source_qc = source_hydrometeors.get("QC", np.zeros_like(vapor))
    source_rh = (vapor + source_qc) / np.maximum(
        saturation_specific_humidity(temperature, pressure), 1.0e-12
    )
    source_rh = np.clip(source_rh, 0.0, float(np.max(source_rh)) if has_qc else 1.0)
    target_rh = _interpolate_with_column_plan(plan, source_rh, lower_gradient_bounds=(0.0, 0.0))
    target_other_hydrometeors = {
        name: _interpolate_with_column_plan(
            plan,
            profile,
            lower_gradient_bounds=(0.0, 0.0),
            nonnegative=True,
        )
        for name, profile in source_hydrometeors.items()
        if name != "QC"
    }
    lower = plan.anchor_source_lower
    upper = plan.anchor_source_upper
    anchor_logp = log_pressure[lower] + plan.anchor_source_fraction * (
        log_pressure[upper] - log_pressure[lower]
    )
    return _PreparedColumn(
        target_t, provisional_p, target_u, target_v, target_rh, target_other_hydrometeors,
        has_qc, float(np.exp(anchor_logp)),
    )


def reconstruct_column_state_with_plan(
    *,
    plan: ColumnRemapPlan,
    temperature_k: np.ndarray,
    pressure_pa: np.ndarray,
    qv: np.ndarray,
    u_ms: np.ndarray,
    v_ms: np.ndarray,
    hydrometeors: dict[str, np.ndarray] | None = None,
    validate_fields: bool = True,
    integrate_log_pressure: LogPressureIntegrator = _integrate_log_pressure,
    reuse_pressure_terms: bool = False,
    include_derived_fields: bool = True,
) -> tuple[dict[str, np.ndarray], ColumnDiagnostics]:
    """Solve the planned column after validation, unless fields were bulk validated."""
    prepared = _prepare_column_state(
        plan=plan, temperature_k=temperature_k, pressure_pa=pressure_pa, qv=qv,
        u_ms=u_ms, v_ms=v_ms, hydrometeors=hydrometeors, validate_fields=validate_fields,
    )
    target_t = prepared.temperature
    target_rh = prepared.relative_humidity
    has_qc = prepared.has_qc
    target_p = prepared.provisional_pressure
    if reuse_pressure_terms:
        saturation_pressure, vapor_fraction, cloud_fraction, other_condensate = (
            prepared.pressure_terms()
        )

    for _ in range(8):
        if reuse_pressure_terms:
            target_qsat = _specific_humidity_at_saturation(saturation_pressure, target_p)
            updated_qv = vapor_fraction * target_qsat
            updated_qc = cloud_fraction * target_qsat if has_qc else cloud_fraction
            condensate = updated_qc + other_condensate
        else:
            target_qsat = saturation_specific_humidity(target_t, target_p)
            updated_qv = np.minimum(target_rh, 1.0) * target_qsat
            updated_qc = (
                np.maximum(target_rh - 1.0, 0.0) * target_qsat
                if has_qc
                else np.zeros_like(updated_qv)
            )
            condensate = updated_qc + sum(
                prepared.other_hydrometeors.values(), start=np.zeros_like(updated_qc)
            )
        updated_p = _hydrostatic_pressure_with_plan(
            plan,
            target_t,
            updated_qv,
            anchor_pressure_pa=prepared.anchor_pressure,
            condensate=condensate,
            integrate_log_pressure=integrate_log_pressure,
        )
        converged = np.allclose(updated_p, target_p, rtol=1.0e-10, atol=1.0e-5)
        target_qv, target_qc, target_p = updated_qv, updated_qc, updated_p
        if converged:
            break

    result = prepared.state(
        target_p, target_qv, target_qc, condensate, include_derived_fields=include_derived_fields,
    )
    return result, _planned_column_diagnostics(plan)


def reconstruct_column_state_fast(
    *,
    source_hhl_m: np.ndarray,
    target_hhl_m: np.ndarray,
    temperature_k: np.ndarray,
    pressure_pa: np.ndarray,
    qv: np.ndarray,
    u_ms: np.ndarray,
    v_ms: np.ndarray,
    hydrometeors: dict[str, np.ndarray] | None = None,
    validate_fields: bool = True,
    target_hfl_m: np.ndarray | None = None,
    integrate_log_pressure: LogPressureIntegrator = _integrate_log_pressure,
    reuse_pressure_terms: bool = False,
    include_derived_fields: bool = True,
) -> tuple[dict[str, np.ndarray], ColumnDiagnostics]:
    """Use an ephemeral remap plan without retaining per-column Python objects.

    This is the production-oriented opt-in entry point for callers that still
    reconstruct columns independently.  A future batch implementation should
    store compact plan arrays rather than millions of ``ColumnRemapPlan``
    instances.
    """
    plan = build_column_remap_plan(
        source_hhl_m=source_hhl_m,
        target_hhl_m=target_hhl_m,
        target_hfl_m=target_hfl_m,
    )
    return reconstruct_column_state_with_plan(
        plan=plan,
        temperature_k=temperature_k,
        pressure_pa=pressure_pa,
        qv=qv,
        u_ms=u_ms,
        v_ms=v_ms,
        hydrometeors=hydrometeors,
        validate_fields=validate_fields,
        integrate_log_pressure=integrate_log_pressure,
        reuse_pressure_terms=reuse_pressure_terms,
        include_derived_fields=include_derived_fields,
    )
