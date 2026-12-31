"""Map how far a cell lies from the terrain of calibration stations, without wind labels."""

from pathlib import Path
import os
import sys

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from .boundary import GRID
from .conditional import HOUR
from .corridor_grid import STATIC, TREES
from .corridor_score import setup
from .monthly_sensitivity import SHA
from .operational import locate
from .produce import digest
from .publish import write_text
from .season_budget import read
from .season_score import point_series

K = 10
FEATURES = ("TOPO_TPI_2000M", "TOPO_TPI_500M", "TOPO_DEM")
SAMPLES = {
    2019: ("monthly-monthly-401498b", SHA),
    2023: ("replica-631e906", "80866377ccf7298972f1c5038229f6f6124881f11e94e25cae60b06fc7d2d283"),
}
NODATA = -9999.0


def reference(train):
    """Calibrate the cutoff with one vote per training station, excluding self."""
    if train.ndim != 2 or train.shape[1] != 3 or len(train) <= K or not np.isfinite(train).all():
        raise ValueError("incomplete training terrain")
    scale = train.std(0, dtype=float)
    if min(scale) <= 0:
        raise ValueError("constant terrain feature")
    tree = cKDTree(train / scale)
    radii = tree.query(train / scale, k=[K + 1])[0][:, 0]
    cutoff = np.quantile(radii, 0.9)
    if not cutoff > 0:
        raise ValueError("degenerate reference")
    return tree, scale, cutoff


def ratio(ref, query):
    tree, scale, cutoff = ref
    if query.ndim != 2 or query.shape[1] != 3 or not np.isfinite(query).all():
        raise ValueError("invalid target terrain")
    return (tree.query(query / scale, k=[K])[0][:, 0] / cutoff).astype("f4")


def frozen(when, x):
    """Replay the training draw on predictor availability. Never condition on target winds."""
    train = (when - HOUR >= np.datetime64("2020-01-08")) & (
        when - HOUR < np.datetime64("2020-12-31T22")
    )
    valid = np.isfinite(x[..., 0]) & train[:, None]
    rows = np.flatnonzero(valid)
    if train.sum() != 8590 or len(rows) != 3055433:
        raise ValueError("changed calibration eligibility")
    draw = np.random.default_rng(2020).choice(rows, 400000, replace=False)
    sites = np.unique(draw % x.shape[1])
    terrain = x[0, sites, 2:5]
    if not np.all(x[:, sites, 2:5] == terrain):
        raise ValueError("terrain varies by hour")
    print("sampled calibration sites", len(sites), flush=True)
    return terrain


def publish(path, x, y, grid, ref):
    import rasterio
    from rasterio.transform import from_origin

    if (
        path.exists()
        or path.with_suffix(".tif.ready").exists()
        or not np.all(np.diff(x) == 250)
        or not np.all(np.diff(y) == 250)
        or grid.shape != (len(y), len(x))
        or not np.isfinite(grid).all()
        or ((grid < 0) & (grid != NODATA)).any()
    ):
        raise ValueError("invalid destination, transform or support")
    tmp = path.with_suffix(".partial.tif")
    if tmp.exists():
        raise ValueError("unsealed output")
    transform = from_origin(x[0] - 125, y[-1] + 125, 250, 250)
    tree, scale, cutoff = ref
    with rasterio.open(
        tmp,
        "w",
        driver="GTiff",
        crs="EPSG:2056",
        transform=transform,
        dtype="float32",
        count=1,
        width=len(x),
        height=len(y),
        nodata=NODATA,
        tiled=True,
        compress="deflate",
        predictor=3,
    ) as f:
        f.write(grid[::-1], 1)
        f.set_band_description(1, "Terrain distance ratio, larger values indicate fewer analogues")
        f.update_tags(
            features=" ".join(FEATURES),
            scales_m=" ".join(map(str, scale)),
            k=K,
            training_sites=tree.n,
            reference_p90=cutoff,
            grid_sha=STATIC,
            swiss_mask_source=GRID,
            correction_sha=TREES,
            interpretation="Above one exceeds the 90th percentile of leave-one-out training radii. No probability interpretation.",
        )
    with rasterio.open(tmp) as f:
        if (
            f.crs.to_epsg() != 2056
            or f.transform != transform
            or f.nodata != NODATA
            or int(f.tags()["k"]) != K
        ):
            raise ValueError("changed spatial metadata")
        np.testing.assert_array_equal(f.read(1)[::-1], grid)
        np.testing.assert_array_equal(f.read_masks(1)[::-1] > 0, grid != NODATA)
    sha = digest(tmp)
    os.replace(tmp, path)
    write_text(path.with_suffix(".tif.ready"), sha + "\n")
    print(path, sha)


def geography(h, ids):
    a = h / "withhold-97fcc84/grid.npz"
    b = h.parent / "sek2020/grid.npz"
    if digest(a) != STATIC or digest(b) != GRID:
        raise ValueError("changed surface or mask")
    with np.load(a) as g, np.load(b) as s:
        x, y = g["x"], g["y"]
        np.testing.assert_array_equal(s["e"], x)
        np.testing.assert_array_equal(np.sort(s["n"]), y)
        np.testing.assert_array_equal(g["TOPO_DEM"], s["dem"])
        valid = s["swiss"]
        if valid.dtype != bool or valid.sum() != 660634:
            raise ValueError("wrong Swiss mask")
        use = np.isin(s["sites"], ids)
        np.testing.assert_array_equal(s["sites"][use], ids)
        east, north = s["sx"][use], s["sy"][use]
        i, dx = locate(x, east)
        j, dy = locate(y, north)
        if min(dx.min(), dy.min()) < 10000:
            raise ValueError("station in rim")
        terrain = np.stack([g[k] for k in FEATURES], axis=-1)
    return x, y, valid, terrain, i, j, east, north


def run(h, mode):
    if mode not in ("pilot", "national"):
        raise ValueError("unknown test")
    _, ids, when, x, _, z, _ = setup(h)
    ref = reference(frozen(when, x))
    east, north, valid, terrain, i, j, e, n = geography(h, ids)
    cell = ratio(ref, terrain[j, i])
    point = ratio(ref, z[0, :, 2:5])
    print(
        "scales and cutoff",
        ref[1],
        ref[2],
        "flags cell/point",
        sum(cell > 1),
        sum(point > 1),
        "outside mask",
        sum(~valid[j, i]),
        flush=True,
    )
    if mode == "national":
        original = pd.read_csv("../pilot/sites.csv").query("year==2019")
        np.testing.assert_array_equal(original.site, ids)
        np.testing.assert_array_equal(original.cell.to_numpy(dtype="f4"), cell)
        grid = np.full(valid.shape, NODATA, dtype="f4")
        grid[valid] = ratio(ref, terrain[valid])
        np.testing.assert_array_equal(grid[j, i][valid[j, i]], cell[valid[j, i]])
        publish(Path("terrain_support.tif"), east, north, grid, ref)
        print("flagged over Switzerland", sum(grid[valid] > 1), "of", valid.sum())
    results = []
    for year, (folder, sha) in SAMPLES.items():
        d = read(h / folder / "sample.npz", sha)
        p = point_series(h, year)
        for source in (p, d):
            np.testing.assert_array_equal(source["ids"], ids)
        ix = np.searchsorted(p["ending"], d["ending"])
        np.testing.assert_array_equal(p["ending"][ix], d["ending"])
        np.testing.assert_array_equal(p["obs"][ix], d["obs"])
        np.testing.assert_array_equal(p["tpi"], z[0, :, 2])
        y = d["obs"]
        ok = np.isfinite(y)
        event = y > 8
        speed = d["projected"][..., 0]
        inside = (y >= d["lower"]) & (y <= d["upper"])
        if not np.isfinite(speed + d["lower"] + d["upper"]).all() or not ok.any(0).all():
            raise ValueError("missing trial fields")
        annual = p["directional"] - p["obs"]
        results.append(
            pd.DataFrame(
                dict(
                    year=year,
                    site=ids,
                    easting=e,
                    northing=n,
                    swiss=valid[j, i],
                    tpi=p["tpi"],
                    cell=cell,
                    point=point,
                    n=ok.sum(0),
                    mae=np.nanmean(abs(speed - y), 0),
                    blend=np.nanmean(abs(d["grid_blend"][..., 0] - y), 0),
                    bias=np.nanmean(speed - y, 0),
                    covered=inside.sum(0),
                    events=event.sum(0),
                    hits=(event & (speed > 8)).sum(0),
                    strong_covered=(event & inside).sum(0),
                    annual_point_mae=np.nanmean(abs(annual), 0),
                    point_mean_error=abs(np.nanmean(annual, 0)),
                )
            )
        )
        if mode == "pilot":
            break
    sites = pd.concat(results)
    sites.to_csv("sites.csv", index=False, float_format="%.12g")
    for (year, flag), a in sites.groupby(["year", sites.cell > 1]):
        print(
            year,
            flag,
            len(a),
            a.mae.mean(),
            a.blend.mean(),
            a.covered.sum() / a.n.sum(),
            a.events.sum(),
            a.hits.sum(),
            a.strong_covered.sum(),
        )


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
