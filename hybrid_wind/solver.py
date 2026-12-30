"""Project terrain-following mass fluxes using a separable pressure solve.

All volumes have axes z, y, x, oriented bottom up, south to north, west to
east. The conserved quantities live on faces, not at the output points.
Lateral flux is fixed, terrain impermeable and the upper face is open.
The local Cartesian approximation is for small domains.
"""

from dataclasses import dataclass

import numpy as np
from scipy.fft import dctn, idctn


@dataclass
class Flux:
    x: np.ndarray
    y: np.ndarray
    z: np.ndarray

    def residual(self):
        return np.diff(self.x, axis=2) + np.diff(self.y, axis=1) + np.diff(self.z, axis=0)


def faces(a, axis):
    b = np.moveaxis(a, axis, 0)
    f = np.concatenate((b[:1], (b[:-1] + b[1:]) * 0.5, b[-1:]))
    return np.moveaxis(f, 0, axis)


def centers(a, axis):
    b = np.moveaxis(a, axis, 0)
    return np.moveaxis((b[1:] + b[:-1]) * 0.5, 0, axis)


def project(flux, dz, dx, vertical_weight=1.0):
    """Minimum weighted squared flux correction subject to discrete continuity.

    Horizontal transports are divided by dx so each term is kg/m²/s.
    Layer-mean thickness in the correction weights permits separation.
    Local thickness and density enter the actual transports. A zero potential
    above the top fixes the constant horizontal mode. No bottom correction.
    """
    if not (np.isfinite([dx, vertical_weight]).all() and dx > 0 and vertical_weight > 0):
        raise ValueError("invalid grid or weight")
    nz, ny, nx = dz.shape
    if (
        flux.x.shape != (nz, ny, nx + 1)
        or flux.y.shape != (nz, ny + 1, nx)
        or flux.z.shape != (nz + 1, ny, nx)
        or np.any(flux.z[0] != 0)
        or not np.isfinite(dz).all()
        or np.min(dz) <= 0
    ):
        raise ValueError("inconsistent grid, thickness or surface flux")
    thickness = np.mean(dz, axis=(1, 2), dtype=float)
    horizontal = thickness[:, None, None] / dx**2
    vertical = np.zeros(nz + 1)
    vertical[1:-1] = 2 / (thickness[1:] + thickness[:-1])
    vertical[-1] = 2 / thickness[-1]
    vertical /= vertical_weight

    def modes(n):
        return 4 * np.sin(np.arange(n) * (np.pi / (2 * n))) ** 2

    residual = flux.residual().astype(float)
    rhs = dctn(residual, axes=(1, 2), norm="ortho")
    diag = horizontal * (modes(ny)[:, None] + modes(nx))
    diag += (vertical[1:] + vertical[:-1])[:, None, None]
    # Thomas algorithm independently for every horizontal cosine mode.
    for k in range(1, nz):
        factor = vertical[k] / diag[k - 1]
        diag[k] -= factor * vertical[k]
        rhs[k] += factor * rhs[k - 1]
    rhs[-1] /= diag[-1]
    for k in range(nz - 2, -1, -1):
        rhs[k] = (rhs[k] + vertical[k + 1] * rhs[k + 1]) / diag[k]
    p = idctn(rhs, axes=(1, 2), norm="ortho")
    out = Flux(*(a.astype(float) for a in (flux.x, flux.y, flux.z)))
    out.x[:, :, 1:-1] += horizontal * np.diff(p, axis=2)
    out.y[:, 1:-1] += horizontal * np.diff(p, axis=1)
    out.z[1:-1] += vertical[1:-1, None, None] * np.diff(p, axis=0)
    out.z[-1] -= vertical[-1] * p[-1]
    err = np.max(np.abs(out.residual()))
    if not np.isfinite(err) or err > 1.0e-9 * max(1.0, np.max(abs(residual))):
        raise ArithmeticError(f"unbalanced mass flux {err}")
    return out


@dataclass
class Wind:
    u: np.ndarray
    v: np.ndarray
    w: np.ndarray
    rho: np.ndarray


class Terrain:
    def __init__(self, interfaces, heights, dx):
        self.dx = float(dx)
        self.dz = np.diff(interfaces.astype(float), axis=0)
        self.agl = heights - interfaces[0]
        if (
            heights.shape != self.dz.shape
            or min(heights.shape) < 2
            or not np.all((heights > interfaces[:-1]) & (heights < interfaces[1:]))
            or not np.isfinite(self.dx)
            or self.dx <= 0
        ):
            raise ValueError("invalid mass or interface heights")
        self.sy, self.sx = np.gradient(interfaces.astype(float), self.dx, axis=(1, 2))
        self.mix = ((10 - self.agl[0]) / (self.agl[1] - self.agl[0])).clip(0, 1)

    def at10(self, wind):
        # Hold first value below the lowest mass centre (nominally 10 m).
        return tuple(a[0] + self.mix * (a[1] - a[0]) for a in (wind.u, wind.v))

    def balance(
        self, wind, speed_target=None, fraction=0.0, depth=100.0, *, increments=False, tangent=False
    ):
        u, v, w, rho = (np.asarray(a, dtype=float) for a in (wind.u, wind.v, wind.w, wind.rho))
        if (
            any(a.shape != self.dz.shape or not np.isfinite(a).all() for a in (u, v, w, rho))
            or rho.min() <= 0
        ):
            raise ValueError("invalid background")
        # Optionally keep flow through sloping interfaces unchanged during
        # statistical adjustment. The implied physical W then changes by
        # slope dot delta(horizontal wind) before the pressure projection.
        original_u, original_v = u, v
        if fraction:
            if (
                not 0 < fraction <= 1
                or not 0 < depth < np.inf
                or speed_target is None
                or speed_target.shape != u.shape[1:]
                or not np.isfinite(speed_target).all()
                or speed_target.min() < 0
            ):
                raise ValueError("invalid scalar target or weighting")
            # Lift a speed innovation along the incoming vector. Near calm
            # directions are poorly defined, so shrink the increment smoothly.
            a, b = self.at10(wind)
            speed = np.hypot(a, b)
            scale = fraction * (speed_target - speed) / np.hypot(speed, 0.5)
            taper = np.exp(-np.maximum(self.agl - 10, 0) / depth)
            u = u + taper * (a * scale)
            v = v + taper * (b * scale)
        mass = rho * self.dz / self.dx
        mx, my, mz = faces(mass, 2), faces(mass, 1), faces(rho, 0)
        geom_u, geom_v = (original_u, original_v) if tangent else (u, v)
        fz = mz * (faces(w, 0) - self.sx * faces(geom_u, 0) - self.sy * faces(geom_v, 0))
        fz[0] = 0
        background = Flux(mx * faces(u, 2), my * faces(v, 1), fz)
        result = project(background, self.dz, self.dx)
        if increments:
            # Reconstruct point velocities by transferring only the pressure
            # correction. Re-averaging the background damps grid-scale changes.
            a = u + centers((result.x - background.x) / mx, 2)
            b = v + centers((result.y - background.y) / my, 1)
        else:
            a = centers(result.x / mx, 2)
            b = centers(result.y / my, 1)
        c = centers(result.z / mz + self.sx * faces(a, 0) + self.sy * faces(b, 0), 0)
        return Wind(a, b, c, rho), result
