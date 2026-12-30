"""One independently reproducible hourly analysis from two hicarprep endpoints."""

from datetime import datetime
import hashlib
from pathlib import Path

import netCDF4 as nc
import numpy as np

from preprocessing.hicarprep.rotation import (
    earth_to_grid_wind,
    grid_to_earth_wind,
    hicar_grid_rotation,
)
from .solver import Terrain, Wind


def field(var, index=slice(None)):
    raw = var[index]
    if np.ma.is_masked(raw) or not np.isfinite(raw).all():
        raise ValueError(f"missing or nonfinite {var.name}")
    return np.asarray(raw, dtype=float)


class Domain:
    def __init__(self, path: Path, levels=24):
        with path.open("rb") as stream:
            self.digest = hashlib.file_digest(stream, "sha256").hexdigest()
        with nc.Dataset(path) as f:
            self.x, self.y = field(f["x"]), field(f["y"])
            dx = float(self.x[1] - self.x[0])
            if not np.allclose(np.diff(self.x), dx) or not np.allclose(np.diff(self.y), dx):
                raise ValueError("expected uniform square cells")
            self.lat, self.lon = field(f["lat"]), field(f["lon"])
            self.rotation = hicar_grid_rotation(self.lat, self.lon, dx_m=dx)
            if not 2 <= levels <= len(f["HFL"]):
                raise ValueError("invalid level count")
            self.levels = levels
            self.z = field(f["HFL"], slice(levels))
            self.interfaces = field(f["HHL"], slice(levels + 1))
            self.mesh = Terrain(self.interfaces, self.z, dx)

    def load(self, path: Path, time: datetime):
        with nc.Dataset(path) as f:
            t = f["time"]
            if (
                len(t) != 1
                or nc.num2date(t[0], t.units, calendar=getattr(t, "calendar", "standard")) != time
            ):
                raise ValueError(f"wrong endpoint time in {path}")
            if (
                f.static_sha256 != self.digest
                or f.target_w_vertical_coordinate != "authoritative_static_HFL"
                or f.target_w_terrain_wind_basis != "HICAR_grid_relative"
            ):
                raise ValueError("grid or W convention mismatch")
            for k, ref in [("HHL", self.interfaces), ("HFL", self.z)]:
                np.testing.assert_allclose(field(f[k], slice(len(ref))), ref, rtol=0, atol=0.002)
            u, v, w, p, t, qv, qc, qi = (
                field(f[k], (0, slice(self.levels)))
                for k in ("U", "V", "W", "P", "T", "QV", "QC", "QI")
            )
            u, v = earth_to_grid_wind(u, v, *self.rotation)
            if np.min(p) <= 0 or np.min(t) <= 0 or min(qv.min(), qc.min(), qi.min()) < 0:
                raise ValueError("invalid thermodynamic input")
            rho = p * (1 + qv + qc + qi) / (t * (287.05 + 461.5 * qv))
            return Wind(u, v, w, rho)

    def hour(
        self,
        left,
        right,
        target=None,
        fraction=0.0,
        depth=100.0,
        *,
        increments=False,
        tangent=False,
    ):
        """Two-point quadrature of speed and vector separately, ending UTC.

        Distribute a single hourly scalar target proportionally to endpoint
        speeds. Each endpoint projection is local to this analysis interval.
        Only the speed correction uses station data, direction is diagnostic.
        """
        velocities = []
        errors = []
        speeds = [np.hypot(*self.mesh.at10(w)) for w in (left, right)]
        mean = (speeds[0] + speeds[1]) / 2
        if fraction and (target is None or target.shape != mean.shape or np.any(target < 0)):
            raise ValueError("need collocated hourly speed")
        for w, s in zip((left, right), speeds):
            adjusted = target * s / np.maximum(mean, 1e-6) if fraction else None
            result, flux = self.mesh.balance(
                w, adjusted, fraction, depth, increments=increments, tangent=tangent
            )
            errors.append(float(np.abs(flux.residual()).max()))
            velocities.append(grid_to_earth_wind(*self.mesh.at10(result), *self.rotation))
        uv = np.array(velocities)
        u, v = uv.mean(axis=0)
        speed = np.hypot(uv[:, 0], uv[:, 1]).mean(axis=0)
        if not np.isfinite(uv).all() or np.any(speed + 1e-9 < np.hypot(u, v)):
            raise ArithmeticError("invalid scalar or vector average")
        return dict(u=u, v=v, speed=speed, max_flux_error=max(errors))
