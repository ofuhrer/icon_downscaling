"""Stream the interpolated GP, directional target and interval inputs one hour at a time."""

import os
import re
from time import monotonic

import numpy as np

from .corridor import features
from .corridor_grid import angles, selected, STATIC, TREES
from .corridor_trees import evaluate
from .holdout import MODEL
from .joint import checked, FIELDS
from .produce import digest

NAMES = (*FIELDS, "directional")


def checked_maps(data):
    if data.ndim != 3 or len(data) != len(NAMES) or data.dtype != np.float32:
        raise ValueError("invalid directional checkpoint shape or precision")
    checked(data[:-1])
    if not np.isfinite(data[-1]).all() or data[-1].min() < 0:
        raise ValueError("invalid directional target")
    return data


def identity(key, revision, *, compact=None):
    if (
        len(key) != 10
        or key[2:4] != [MODEL, STATIC]
        or key[6:8] != ["observed", "joint-v1"]
        or not re.fullmatch("[0-9a-f]{40}", revision)
    ):
        raise ValueError("unknown source for directional checkpoint")
    if compact is None:
        compact = os.environ.get("DIRECTIONAL_COMPACT_RIM") == "1"
    mode = "interpolated-directional-rim88-v1" if compact else "interpolated-directional-v1"
    return [*key, mode, TREES, revision]


def rim(shape):
    j, i = np.indices(shape)
    dist = np.minimum.reduce([j, i, shape[0] - 1 - j, shape[1] - 1 - i])
    row, col = np.where(dist < 40)
    return row, col, np.maximum(0, (dist[row, col] - 12) / 28)


def rim_prediction(gp, context, features, rows, cols, shape, *, compact=False):
    """Keep the row order and strip boundaries of the covariance calculation."""
    ny, nx = shape
    addresses = rows * nx + cols
    if (
        len(features) != len(addresses)
        or np.any(np.diff(addresses) <= 0)
        or addresses[0] != 0
        or addresses[-1] != ny * nx - 1
    ):
        raise ValueError("unordered or incomplete rim")
    raw = np.empty(len(rows), dtype="f4")
    if compact and shape != (1060, 1480):
        raise ValueError("compact rim requires the national grid")
    verified = False
    for start in range(0, ny * nx, 32 * nx):
        end = min(ny * nx, start + 32 * nx)
        left, right = np.searchsorted(addresses, [start, end])
        take = addresses[left:right] - start
        # For full interior strips only, remove 116 complete 12-row BLAS tiles
        # per grid line. Retain eight padding positions between the two edges.
        # On the four-thread Balfrin build this also preserves the final partial
        # tile in each group of four lines. Check the actual encoder every hour.
        if compact and start >= 40 * nx and end <= (ny - 40) * nx:
            line, col = np.divmod(take, nx)
            if len(take) != 32 * 80 or np.any((col >= 40) & (col < nx - 40)):
                raise ValueError("incomplete lateral strips")
            slot = line * 88 + np.where(col < 40, col, col - (nx - 88))
            small = np.zeros((32 * 88, features.shape[1]), dtype=features.dtype)
            small[slot] = features[left:right]
            if not verified:
                full = np.zeros((end - start, features.shape[1]), dtype=features.dtype)
                full[take] = features[left:right]
                for ref, alt in zip(gp.encode(full), gp.encode(small), strict=True):
                    if not np.array_equal(ref[take], alt[slot]):
                        raise ValueError("compact rim changed the encoder")
                verified = True
            raw[left:right] = gp.predict(context, small, rows=slot)[0]
            continue
        # Empty padding never enters the covariance.
        mat = np.zeros((end - start, features.shape[1]), dtype=features.dtype)
        mat[take] = features[left:right]
        raw[left:right] = gp.predict(context, mat, rows=take)[0]
    return raw.astype(float)


class DirectionalMaps:
    """Derive the taper directly from parent inputs, without an archived control run."""

    def __init__(self, trees, key, grid, stations, *, workers=1):
        self.workers = workers
        self.compact = os.environ.get("DIRECTIONAL_COMPACT_RIM") == "1"
        self.key = identity(key, os.environ["COORDINATOR_COMMIT"], compact=self.compact)
        if not trees.with_suffix(".npz.ready").is_file() or digest(trees) != TREES:
            raise ValueError("invalid directional tree file")
        with np.load(trees) as fit:
            if not set(fit["ids"]) <= set(stations["excluded"]) or set(fit["ids"]) & set(
                stations["ids"]
            ):
                raise ValueError("unexpected station split")
            # The scalar calibration uses 'expanded' outside 2020, the corresponding tree fit is 'table'.
            name = "table" if key[-1] == "expanded" else key[-1]
            self.model = (fit[name + "_offset"], fit[name + "_trees"])
        dem = grid["TOPO_DEM"]
        j, i, self.weight = selected(dem.shape)
        self.cells = (j, i)
        self.border = rim(dem.shape)
        self.terrain = (
            grid["TOPO_TPI_2000M"][j, i],
            grid["TOPO_TPI_500M"][j, i],
            dem[j, i],
            angles(dem, j, i),
        )

    def taper(self, field, gp, context, terrain, coarse, sx_col, table, az, h):
        j, i, weight = self.border
        # Only the transition zone needs the replicated prediction. Use the original
        # parent sector here, not the interpolated instantaneous wind direction.
        y, x = j // 4, i // 4
        mat = np.empty((len(j), len(gp.names)), dtype="f4")
        for k, v in terrain.items():
            if k != sx_col:
                mat[:, k] = v[j, i]
        mat[:, sx_col] = table[az.reshape(265, 370)[y, x], j, i]
        for k, v in coarse.items():
            mat[:, k] = v[h, 0, 0] if v.shape[1] == 1 else v[h, y, x]
        raw = rim_prediction(gp, context, mat, j, i, field.shape, compact=self.compact)
        field[j, i] = raw + weight * (field[j, i] - raw)

    def update(self, block, gp, context, terrain, coarse, fine, sx_col, table, az, h):
        base = block[0]
        start = monotonic()
        self.taper(base, gp, context, terrain, coarse, sx_col, table, az, h)
        tapered = monotonic()
        pos = self.cells
        weather = {
            name: fine[gp.names.index("NWP_" + name)][pos][None, :]
            for name in ("U_10M_AV", "V_10M_AV", "WSPEED_10M_AV", "U_ml71", "V_ml71", "WSPEED_ml71")
        }
        weather["SX_500M_10M"] = terrain[sx_col][pos][None, :]
        X = features(base[pos][None, :], weather, *self.terrain)
        prepared = monotonic()
        corrected = evaluate(self.model, X, workers=self.workers)[0]
        evaluated = monotonic()
        self.times = (tapered - start, prepared - tapered, evaluated - prepared)
        target = base.copy()
        target[pos] = base[pos] + self.weight * (corrected - base[pos])
        return checked_maps(np.concatenate([block, target[None]]))
