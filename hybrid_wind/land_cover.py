"""Extract static 200 m surface fractions aligned with the frozen comparison grid."""

from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .boundary import GRID
from .produce import digest
from .publish import write_text
from .replay import save


def fractions(land, water_mask, ice, shares):
    """Group the WorldCover-to-USGS classes. Keep remainder implicit."""
    if (
        land.ndim != 2
        or land.shape != water_mask.shape
        or land.shape != ice.shape
        or shares.shape != (24, *land.shape)
        or not np.isfinite(shares).all()
        or (shares < 0).any()
        or (shares > 1).any()
        or not np.isin(water_mask, [0, 1]).all()
        or not np.isin(land, np.arange(1, 25)).all()
    ):
        raise ValueError("invalid static surface")
    np.testing.assert_allclose(shares.sum(0, dtype=float), 1, atol=1e-5, rtol=0)
    np.testing.assert_array_equal(land == 16, water_mask == 0)
    np.testing.assert_allclose(ice, shares[23], atol=1e-6, rtol=0)
    return dict(tall=shares[0] + shares[14], water=shares[15], ice=shares[23], bare=shares[18])


def run(s):
    src = (
        s
        / "seasonal_8day_alpha1_sxoff_rrtmgp_v1/input/terrain/domain_static_swiss_200m_terrain_radiation.nc"
    )
    grid = s / "sek2020_v1/grid.npz"
    if not src.with_suffix(".nc.ready").is_file() or digest(grid) != GRID:
        raise ValueError("unpublished domain or unexpected grid")
    with nc.Dataset(src) as f, np.load(grid) as g:
        for k in ("lat", "lon"):
            np.testing.assert_allclose(field(f[k]).squeeze(), g[k], rtol=0, atol=5e-5)
        for k in ("landmask", "glacier_fraction", "topo"):
            np.testing.assert_array_equal(field(f[k]).squeeze(), g[k])
        np.testing.assert_array_equal(field(f["landuse_category"]), np.arange(1, 25))
        shares = field(f["landuse_fraction"]).squeeze().astype("f4")
        land = field(f["landuse"]).squeeze()
        print(
            "shape, categories, mixed cells",
            shares.shape,
            np.unique(land),
            int((shares.max(0) < 1).sum()),
            flush=True,
        )
        result = fractions(land, g["landmask"], g["glacier_fraction"], shares)
        for k, v in result.items():
            print(k, float(v.mean()), float(v.max()))
        epoch = str(getattr(f["landuse_fraction"], "epoch_valid_from", "unspecified"))
    out = Path("cover.npz")
    save(out, grid=GRID, epoch=epoch, source=digest(src), **result)
    print("epoch", epoch, "sha", digest(out))
    write_text(Path("cover.sha256"), digest(out) + "  cover.npz\n")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
