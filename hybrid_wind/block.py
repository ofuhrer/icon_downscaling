"""Stream direct REA-L endpoints through the validated hourly publication driver."""

from dataclasses import replace
from pathlib import Path

import netCDF4 as nc
import numpy as np

from preprocessing.hicarprep.remap import RBFWeights, grid_fingerprint
from preprocessing.hicarprep.pipeline import _remap_vertical_interfaces
from .analysis import Domain, field
from .direct import remap_wind
from .produce import digest


class DirectDomain(Domain):
    forcing_method = "native LV95, REA-L U/V/W, exponential density"

    def __init__(self, path: Path, backend="numba"):
        super().__init__(path)
        self.backend = backend
        folder = path.parent
        with nc.Dataset(path) as f:
            if f.epsg != 2056 or not np.all(np.diff(self.x) == 250):
                raise ValueError("expected 250 m LV95")
            self.hhl = field(f["HHL"], slice(28))
            self.hfl = field(f["HFL"], slice(27))
            self.support = field(f["support"])
        op = RBFWeights.read(folder / "weights.nc")
        if grid_fingerprint(self.lat, self.lon) != op.target_fingerprint:
            raise ValueError("wrong target")
        self.provenance = dict(
            hhl=digest(folder / "HHL.npy"),
            donors=digest(folder / "donors.npy"),
            source=op.source_fingerprint,
            target=op.target_fingerprint,
            weights=digest(folder / "weights.nc"),
        )
        donors = np.load(folder / "donors.npy")
        np.testing.assert_array_equal(np.unique(op.donor_index), donors)
        self.op = replace(op, donor_index=np.searchsorted(donors, op.donor_index))
        self.geom, _ = _remap_vertical_interfaces(
            np.load(folder / "HHL.npy"), self.op, rbf_backend=backend
        )
        # The outer ring of the LV95 terrain comes directly from the driving grid.
        edge = self.support == 0
        if not edge.any():
            raise ValueError("missing terrain transition")
        np.testing.assert_allclose(self.hhl[0][edge], self.geom[0][edge], atol=1e-4, rtol=0)

    def load(self, path, time):
        with np.load(path) as f:
            if str(f["valid"]) != time.isoformat() or any(
                str(f[k]) != v for k, v in self.provenance.items()
            ):
                raise ValueError("endpoint time or provenance mismatch")
            state = remap_wind(
                self, self.geom, self.op, self.hhl, self.hfl, None, self.backend, fields=f
            )
        if not np.isfinite(state.w).all() or np.abs(state.w).max() > 100:
            raise ValueError("invalid vertical wind")
        return state
