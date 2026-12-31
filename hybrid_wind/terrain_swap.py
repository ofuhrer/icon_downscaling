"""Replace only static predictors in the dated 2020 station GP, with weather held fixed."""

from math import comb
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .additional_reports import NETWORK
from .corridor_events import PREDICTIONS
from .corridor_station_effect import NETWORK_MASK
from .dense_score import speed_metrics
from .holdout import MODEL
from .neighbourhood_score import TERRAIN
from .network_replay import inputs
from .operational import locate
from .portable import Frozen
from .produce import digest
from .season_budget import groups, read
from .valley_exposure import ARCHIVE

BLOCKS = {
    "position": ("EASTING", "NORTHING"),
    "elevation": ("DEM", "model_elevation_difference"),
    "tpi2k": ("TPI_2000M",),
    "tpi500": ("TPI_500M",),
    "slope": ("SN_DERIVATIVE_2000M_SIGRATIO1", "WE_DERIVATIVE_2000M_SIGRATIO1"),
}


def allocate(values):
    """Average marginal effects over all orders of replacing predictor groups."""
    if len(values) != 2 ** len(BLOCKS) or not np.isfinite(values).all():
        raise ValueError("missing predictor combination")
    k = len(BLOCKS)
    terms = {}
    for i, key in enumerate(BLOCKS):
        flag = 1 << i
        terms[key] = sum(
            (values[j + flag] - values[j]) / (k * comb(k - 1, j.bit_count()))
            for j in range(len(values))
            if not j & flag
        )
    np.testing.assert_allclose(sum(terms.values()), values[-1] - values[0], atol=1e-10, rtol=0)
    return terms


def replacements(gp, features, grid):
    idx = {key: gp.names.index("TOPO_" + key) for group in BLOCKS.values() for key in group}
    if len(idx) != sum(s.startswith("TOPO_") for s in gp.names):
        raise ValueError("unaccounted terrain predictors")
    e, n = (features[0, :, idx[k]] for k in ("EASTING", "NORTHING"))
    i, dx = locate(grid["x"], e)
    j, dy = locate(grid["y"], n)
    if min(dx.min(), dy.min()) <= 0:
        raise ValueError("off grid")
    data = {}
    positions = {}
    for label, keys in BLOCKS.items():
        col = np.array([idx[k] for k in keys])
        values = np.column_stack([grid["TOPO_" + k][j, i] for k in keys])
        for k, pos, x in zip(keys, col, values.T, strict=True):
            orig = features[0, :, pos]
            if not (features[:, :, pos] == orig).all():
                raise ValueError("topography changed during year")
            data[k] = orig
            data["cell_" + k] = x
        positions[label] = (col, values)
    np.testing.assert_array_equal(data["cell_EASTING"], grid["x"][i])
    np.testing.assert_array_equal(data["cell_NORTHING"], grid["y"][j])
    return positions, data


def four_cells(x, y, z, east, north, station):
    """Use the four bracketing centres. Include the remaining error under any convex weights."""

    def axis(a, point):
        step = a[1] - a[0]
        if abs(step) != 250 or not np.all(np.diff(a) == step):
            raise ValueError("unexpected grid")
        u = (point.astype(float) - a[0]) / step
        if not np.all((u >= 0) & (u < len(a) - 1)):
            raise ValueError("station lacks four neighbours")
        return u.astype(int), u - np.floor(u)

    i, fx = axis(x, east)
    j, fy = axis(y, north)
    v = np.array([z[j, i], z[j, i + 1], z[j + 1, i], z[j + 1, i + 1]])
    if not np.isfinite(v).all():
        raise ValueError("nonfinite terrain")
    lo, hi = v.min(0), v.max(0)
    bilinear = (1 - fy) * ((1 - fx) * v[0] + fx * v[1]) + fy * ((1 - fx) * v[2] + fx * v[3])
    return dict(lo=lo, hi=hi, bilinear=bilinear, gap=station - np.clip(station, lo, hi))


def predict(gp, fields, reports, positions, interpolated):
    n = reports.shape[1]
    count = len(fields[0]) - n
    variants = np.arange(2 ** len(BLOCKS))
    out = np.empty((len(fields), len(variants) + 1, count))
    for i, (x, y) in enumerate(zip(fields, reports, strict=True)):
        context = gp.condition(x[:n], y, "observed")
        batch = np.broadcast_to(x[n:], (len(variants), count, len(gp.names))).copy()
        for k, name in enumerate(BLOCKS):
            cols, values = positions[name]
            sel = np.flatnonzero(variants & (1 << k))
            batch[np.ix_(sel, np.arange(count), cols)] = values
        extra = batch[-1].copy()
        extra[:, positions["tpi500"][0][0]] = interpolated
        out[i] = gp.predict(context, np.vstack((batch.reshape(-1, len(gp.names)), extra)))[
            0
        ].reshape(len(variants) + 1, count)
    return out


def setup(h, pilot):
    net = h / "network20-ba07284"
    model = h / "portable-be2fa5e/frozen.npz"
    terrain = h / "withhold-97fcc84/grid.npz"
    for f, expected in [
        (model, MODEL),
        (terrain, TERRAIN),
        (net / "archive-mask.npz", NETWORK_MASK),
        (net / "context-2020.npz", NETWORK),
        *((h.parent / f"sek2020/{k}.npz", ARCHIVE[k]) for k in ("annual-context", "annual-target")),
    ]:
        if digest(f) != expected:
            raise ValueError(f"wrong input {f.name}")
    ref = read(h / "corridor-development-8893511/predictions-2020.npz", PREDICTIONS[2020])
    gp = Frozen(model)
    mask, _, rows, ids, fields, y, obs, _, _, tpi = inputs(h.parent, net, gp, pilot)
    m = 24 if pilot else len(ref["ending"])
    np.testing.assert_array_equal(ids, ref["ids"])
    np.testing.assert_array_equal(tpi, ref["tpi"])
    np.testing.assert_array_equal(ref["ending"][:m], np.datetime64("2020-01-01T01") + rows[:m])
    valid = np.isfinite(ref["obs"][:m])
    np.testing.assert_array_equal(obs[:m][valid], ref["obs"][:m][valid])
    if len(mask["context"]) != 121 or set(mask["context"]) & set(ids):
        raise ValueError("invalid context")
    with np.load(terrain) as grid:
        pos, terrain_data = replacements(gp, fields[:m, y.shape[1] :], grid)
        terrain_data.update(
            four_cells(
                grid["x"],
                grid["y"],
                grid["TOPO_TPI_500M"],
                terrain_data["EASTING"],
                terrain_data["NORTHING"],
                terrain_data["TPI_500M"],
            )
        )
    return ref, gp, fields[:m], y[:m], pos, terrain_data


def run(h, pilot):
    ref, gp, fields, y, pos, terrain_data = setup(h, pilot)
    m, ids, tpi = len(fields), ref["ids"], ref["tpi"]
    valid = np.isfinite(ref["obs"][:m])
    all_values = predict(gp, fields, y, pos, terrain_data["bilinear"])
    values = all_values[:, :-1]
    np.testing.assert_allclose(values[:, 0], ref["gp"][:m], atol=2e-5, rtol=0)
    print("hours, max control difference", m, abs(values[:, 0] - ref["gp"][:m]).max())
    if pilot:
        return
    means = np.where(valid[:, None, :], values, 0).sum(0) / valid.sum(0)
    hourly = np.nanmean(abs(values - ref["obs"][:, None, :]), axis=0)
    mean_error = abs(means - np.nanmean(ref["obs"], axis=0, dtype=float))
    frame = pd.DataFrame(
        dict(
            site=ids,
            n=valid.sum(0),
            **terrain_data,
            station=means[0],
            cell=means[-1],
            change=means[-1] - means[0],
            **allocate(means),
            **{"hourly_" + k: v for k, v in allocate(hourly).items()},
            **{"mean_" + k: v for k, v in allocate(mean_error).items()},
        )
    )
    frame.to_csv("sites.csv", index=False)
    results = []
    for label, sites in groups(tpi).items():
        print(label, frame.loc[sites, ["change", *BLOCKS]].mean().round(4).to_dict())
        cell = 2 ** len(BLOCKS) - 1
        restore = {key: cell ^ (1 << i) for i, key in enumerate(BLOCKS)}
        restore["both_tpi"] = restore["tpi2k"] & restore["tpi500"]
        for key, j in [
            ("station", 0),
            ("cell", cell),
            ("interpolate_tpi500", -1),
            *(("restore_" + k, v) for k, v in restore.items()),
        ]:
            results.append(
                dict(
                    group=label,
                    method=key,
                    **speed_metrics(ref["obs"][:, sites], all_values[:, j, sites]),
                )
            )
    pd.DataFrame(results).to_csv("scores.csv", index=False)


if __name__ == "__main__":
    run(Path(sys.argv[1]), {"pilot": True, "year": False}[sys.argv[2]])
