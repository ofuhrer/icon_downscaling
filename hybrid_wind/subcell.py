"""Compare station, centre and area speed estimands under fixed 2020 weather."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .dense_score import speed_metrics
from .season_budget import groups, read
from .subcell_extract import GRID, KEYS, OFFSETS, SITES
from .terrain_swap import BLOCKS, setup

PATCH = "2c77058c76aea846e226a9c8ccc2c833069ddcefaadff9bd633976d490cb801b"
CENTRE = 12


def subpoints(a, sta):
    """Get all 25 predictors and the station's snapped 50 m support, independently."""
    east, north = a["x"], a["y"]
    indices = []
    for axis, name, position in [(east, "EASTING", "e"), (north, "NORTHING", "n")]:
        np.testing.assert_array_equal(axis, axis[:, 5, None] + OFFSETS)
        if (abs(a[position] - axis[:, 5]) > 125).any():
            raise ValueError("incorrect 250 m support")
        ix = ((sta[name] - axis[:, 5]) / 50 + 5).astype(int)
        if not np.all((0 <= ix) & (ix <= 10)):
            raise ValueError("station outside patch")
        np.testing.assert_array_equal(axis[np.arange(len(ix)), ix], sta[name])
        indices.append(ix)
    i, j = indices
    ids = np.arange(len(j))
    sub = {}
    for key in KEYS:
        np.testing.assert_array_equal(a[key][ids, j, i], sta[key.upper()])
        sub[key.upper()] = a[key][:, 3:8, 3:8].reshape(len(i), 25)
    sub["EASTING"] = np.tile(east[:, 3:8], (1, 5))
    sub["NORTHING"] = np.repeat(north[:, 3:8], 5, axis=1)
    same = (abs(i - 5) <= 2) & (abs(j - 5) <= 2)
    snapped = 5 * (j - 3) + (i - 3)
    return sub, same, snapped


def quadrature(tpi):
    """Choose the centre rank in each equal-mass stratum of 500 m TPI."""
    if tpi.ndim != 2 or tpi.shape[1] != 25 or not np.isfinite(tpi).all():
        raise ValueError("need 25 finite values per cell")
    return np.argsort(tpi, axis=1, kind="stable")[:, 2::5]


def static(h, ref, gp, sta):
    a = read(h / "terrain-6036595/patch.npz", PATCH)
    if a["points"] != SITES or a["grid"] != GRID:
        raise ValueError("changed terrain or stations")
    np.testing.assert_array_equal(a["ids"], ref["ids"])
    sub, same, snapped = subpoints(a, sta)
    print("station in geodetic cell", same.sum(), "exceptions", a["ids"][~same], flush=True)
    # Previous terrain-swap coordinates came from snapped predictors, not survey coordinates.
    # Use the geodetic cell for area predictions and its model elevation for every subpoint.
    from .operational import locate

    with np.load(h / "withhold-97fcc84/grid.npz") as g:
        i, _ = locate(g["x"], a["e"])
        j, _ = locate(g["y"], a["n"])
        height = g["TOPO_DEM"][j, i] + g["TOPO_model_elevation_difference"][j, i]
        sub["model_elevation_difference"] = height[:, None] - sub["DEM"]
        for key, values in sub.items():
            np.testing.assert_allclose(
                values[:, CENTRE], g["TOPO_" + key][j, i], atol=0.0005, rtol=0
            )
        sub["model_elevation_difference"][:, CENTRE] = g["TOPO_model_elevation_difference"][j, i]
    keys = [key for group in BLOCKS.values() for key in group]
    cols = np.array([gp.names.index("TOPO_" + key) for key in keys])
    raw = np.stack([sub[k] for k in keys], -1).astype("f4")
    # First 25 represent area. Also evaluate averaged predictors, the rounded station
    # point with grid model height, and the full station feature control separately.
    point = np.stack([sta[k] for k in keys], -1).astype("f4")
    at_mast = point.copy()
    at_mast[:, keys.index("model_elevation_difference")] = height - point[:, keys.index("DEM")]
    probes = np.concatenate(
        [raw, raw.mean(1, keepdims=True, dtype=float), at_mast[:, None], point[:, None]], 1
    )
    return cols, probes.astype("f4"), quadrature(sub["TPI_500M"]), sub["TPI_500M"], same, snapped


def evaluate(gp, fields, y, cols, terrain):
    n = y.shape[1]
    sites, k = terrain.shape[:2]
    result = np.empty((len(y), sites, k))
    for t, (f, reports) in enumerate(zip(fields, y, strict=True)):
        context = gp.condition(f[:n], reports, "observed")
        batch = np.broadcast_to(f[n:, None], (sites, k, len(gp.names))).copy()
        batch[:, :, cols] = terrain
        result[t] = gp.predict(context, batch.reshape(-1, len(gp.names)))[0].reshape(sites, k)
    return result


def summarize(ref, values, rank, tpi, same, snapped):
    area = values[:, :, :25]
    sub = area[:, np.arange(area.shape[1])[:, None], rank]
    assert sub.shape == (*values.shape[:2], 5)
    station = values[:, :, -1]
    actual = area[:, same, snapped[same]]
    np.testing.assert_allclose(actual, values[:, same, -2], atol=2e-5, rtol=0)
    controls = dict(
        station=station,
        matched=values[:, :, -2],
        centre=area[:, :, CENTRE],
        mean_input=values[:, :, 25],
        mean25=area.mean(2),
        rank5=sub.mean(2),
    )
    rows = []
    sites = []
    for name, x in controls.items():
        for label, mask in groups(ref["tpi"]).items():
            delta = x[:, mask] - controls["mean25"][:, mask]
            spread = (sub[:, mask].std(2) if name == "rank5" else 0) - area[:, mask].std(2)
            rows.append(
                dict(
                    method=name,
                    group=label,
                    sites=mask.sum(),
                    **speed_metrics(ref["obs"][:, mask], x[:, mask]),
                    area_mae=abs(delta).mean(),
                    area_bias=delta.mean(),
                    area_p95=np.quantile(abs(delta), 0.95),
                    area_mean_mae=abs(delta.mean(0)).mean(),
                    area_max=abs(delta).max(),
                    area_sd=area[:, mask].std(2).mean(),
                    sd_mae=abs(spread).mean() if name == "rank5" else np.nan,
                )
            )
        valid = np.isfinite(ref["obs"])
        sites.append(
            pd.DataFrame(
                dict(
                    site=ref["ids"],
                    same=same,
                    method=name,
                    cell_tpi=tpi[:, 12],
                    point_tpi=np.where(
                        same, tpi[np.arange(len(same)), np.clip(snapped, 0, 24)], np.nan
                    ),
                    low=tpi.min(1),
                    high=tpi.max(1),
                    n=valid.sum(0),
                    observed=np.nanmean(ref["obs"].astype(float), 0),
                    speed=np.nanmean(np.where(valid, x, np.nan), 0),
                    mean_subcell_sd=area.std(2).mean(0),
                    hourly_area_mae=abs(x - controls["mean25"]).mean(0),
                    hourly_mae=np.nanmean(abs(x - ref["obs"]), 0),
                )
            )
        )
    result = pd.DataFrame(rows)
    result.to_csv("scores.csv", index=False)
    pd.concat(sites).to_csv("sites.csv", index=False)
    print(
        result[
            ["method", "group", "mae", "mean_error", "hits", "false", "area_mae", "area_mean_mae"]
        ]
        .round(4)
        .to_string(index=False)
    )


def run(h, pilot):
    ref, gp, fields, y, _, sta = setup(h, pilot)
    cols, terrain, rank, tpi, same, snapped = static(h, ref, gp, sta)
    values = evaluate(gp, fields, y, cols, terrain)
    delta = abs(values[:, :, -1] - ref["gp"][: len(y)])
    print("hours and maximum station error", len(y), delta.max(), flush=True)
    np.testing.assert_allclose(delta, 0, atol=2e-5, rtol=0)
    if not pilot:
        summarize(ref, values, rank, tpi, same, snapped)


if __name__ == "__main__":
    run(Path(sys.argv[1]), {"pilot": True, "year": False}[sys.argv[2]])
