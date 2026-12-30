"""Test a column-compensated speed correction on a balanced background.

The speed perturbation decays above 10 m, with a compensating return flow
aloft. Cancelling the column integral of each horizontal mass perturbation
lets us integrate continuity directly without changing either vertical
boundary. This diagnostic return flow has no momentum equation.
"""

from dataclasses import dataclass
import numpy as np

from preprocessing.hicarprep.rotation import grid_to_earth_wind
from .solver import Wind, Flux, faces, centers


@dataclass
class Base:
    wind: Wind
    flux: Flux


def prepare(mesh, wind):
    return Base(*mesh.balance(wind, increments=True))


def adjust(mesh, base, scale):
    """Return cell velocity and face transport with a prescribed 10 m multiplier."""
    w = base.wind
    m = w.rho * mesh.dz / mesh.dx
    if scale.shape != m.shape[1:] or not np.isfinite(scale).all() or scale.min() < -1:
        raise ValueError("invalid surface increment")
    z = mesh.agl
    near = np.exp(-np.maximum(z - 10, 0) / 100)
    aloft = np.where(z > 100, np.exp(-0.5 * ((z - 500) / 200) ** 2), 0.0)
    mass = (m * aloft).sum(axis=0)
    if mass.min() <= 0:
        raise ValueError("no compensation layer")
    profile = near - aloft * ((m * near).sum(axis=0) / mass)
    interp = profile[0] + mesh.mix * (profile[1] - profile[0])
    if interp.min() <= 0:
        raise ValueError("unresolved near-surface profile")
    factor = profile * (scale / interp)
    a, b = mesh.at10(w)
    du, dv = factor * a, factor * b
    # Average the mass increments themselves so the local column
    # cancellation survives interpolation to faces on varying terrain.
    x, y = faces(m * du, 2), faces(m * dv, 1)
    x[:, :, [0, -1]] = 0
    y[:, [0, -1]] = 0
    fz = np.zeros_like(base.flux.z)
    fz[1:] = -np.cumsum(np.diff(x, axis=2) + np.diff(y, axis=1), axis=0)
    if not np.isfinite(fz).all() or abs(fz[-1]).max() > 1.0e-10:
        raise ArithmeticError("upper boundary mass perturbation")
    fz[-1] = 0
    total = Flux(base.flux.x + x, base.flux.y + y, base.flux.z + fz)
    dw = centers(fz / faces(w.rho, 0) + mesh.sx * faces(du, 0) + mesh.sy * faces(dv, 0), 0)
    return Wind(w.u + du, w.v + dv, w.w + dw, w.rho), total


def analyze(domain, left, right, target, fraction=0.75):
    mesh = domain.mesh
    endpoints = [left, right]
    speeds = [np.hypot(*mesh.at10(e.wind)) for e in endpoints]
    mean = (speeds[0] + speeds[1]) * 0.5
    if target.shape != mean.shape or target.min() < 0 or not 0 < fraction <= 1:
        raise ValueError("target or weight")
    # Hold the outer edge fixed, with a smooth 2 km transition.
    j, i = np.indices(target.shape)
    distance = np.minimum.reduce([j, i, j.shape[0] - 1 - j, i.shape[1] - 1 - i]) * mesh.dx
    rim = 0.5 - 0.5 * np.cos(np.pi * np.minimum(distance / 2000, 1))
    scale = rim * fraction * (target - mean) / np.hypot(mean, 0.5)
    vectors = []
    errors = []
    diagnostic = []
    dw_peak = []
    dw_rms = []
    for e in endpoints:
        corrected, flux = adjust(mesh, e, scale)
        errors.append(float(abs(flux.residual()).max()))
        dw = corrected.w - e.wind.w
        dw_peak.append(float(abs(dw).max()))
        dw_rms.append(float(np.sqrt(np.mean(dw**2))))
        for wind, save in [(corrected, vectors), (e.wind, diagnostic)]:
            save.append(grid_to_earth_wind(*mesh.at10(wind), *domain.rotation))
    if not np.isfinite(errors + dw_peak).all() or max(errors) > 1.0e-9:
        raise ArithmeticError("bad compensated wind")

    def surface(v):
        v = np.asarray(v)
        u, north = v.mean(axis=0)
        return u, north, np.hypot(v[:, 0], v[:, 1]).mean(axis=0)

    u, v, s = surface(vectors)
    x, y, raw = surface(diagnostic)
    np.testing.assert_allclose(s, raw * (1 + scale), atol=1e-9)
    return dict(
        u=u,
        v=v,
        speed=s,
        max_flux_error=max(errors),
        diagnostic=raw,
        diagnostic_u=x,
        diagnostic_v=y,
        dw_peak=max(dw_peak),
        dw_rms=np.mean(dw_rms),
    )
