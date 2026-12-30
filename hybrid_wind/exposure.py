"""Look up the native 250 m directional exposure using reconstructed winds."""

from pathlib import Path
import numpy as np

from .first_day import sector
from .replay import save


def select(table, az):
    if table.shape != (72, 4 * az.shape[0], 4 * az.shape[1]):
        raise ValueError("mismatched parent and exposure grids")
    y, x = np.indices(table.shape[1:])
    return table[az[y // 4, x // 4], y, x]


def main():
    from analysis.wind2020.extract import B, chunk

    root = B / "full_grid/switzerland/.support/sx_500m.zarr"
    x, y, angle = [chunk(root, k) for k in ("x", "y", "azimuth")]
    print(x[:3], y[:3], angle[:5], angle[-1], flush=True)
    np.testing.assert_array_equal(x, np.arange(2474125, 2844000, 250))
    np.testing.assert_array_equal(np.sort(y), np.arange(1059125, 1324000, 250))
    np.testing.assert_array_equal(angle, np.arange(0, 360, 5))
    table = chunk(root, "SX_RADIUS500")[:, np.argsort(y)]
    for date in ("20050101", "20200211"):
        with np.load(date + ".npz") as raw:
            az = sector(raw)[:, len(raw["ids"]) :].reshape(2, 265, 370)
        sx = np.stack([select(table, a) for a in az])
        if not np.isfinite(sx).all() or np.max(abs(sx)) > 90:
            raise ValueError("invalid terrain exposure")
        save(Path(date + "-sx.npz"), x=x, y=np.sort(y), sx=sx)


if __name__ == "__main__":
    main()
