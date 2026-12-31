"""Does the 2020 scale correction survive changing the terrain to 250 m cell centres?"""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .annual import paired_changes
from .conditional import blocks
from .corridor import features, horizon
from .corridor_axis import apply_models, fit, subset, WIDTH
from .corridor_exposure import descriptors
from .corridor_exposure_score import calendar
from .corridor_score import setup
from .dense_score import speed_metrics
from .operational import locate
from .replay import save
from .season_budget import groups, read
from .subcell import CENTRE, evaluate, static
from .terrain_swap import setup as inputs

POINT = "8f14e09f1b203adbecc5bdfaa11cdb35f9d58580479831a96cde3f1896c17b27"


def geometry(g, east, north):
    """Follow the survey position, which can differ from a snapped 50 m predictor."""
    if east.ndim != 1 or east.shape != north.shape or not np.isfinite(east + north).all():
        raise ValueError("invalid survey positions")
    if not all(np.all(np.diff(g[k]) == 250) for k in ("x", "y")):
        raise ValueError("expected east and north increasing")
    i, dx = locate(g["x"], east)
    j, dy = locate(g["y"], north)
    if min(dx.min(), dy.min()) < 40 * 250:
        raise ValueError("cell may require rim treatment")
    dem = g["TOPO_DEM"]
    return (g["TOPO_TPI_2000M"][j, i], g["TOPO_TPI_500M"][j, i], dem[j, i], horizon(dem, i, j))


def replay(h, meta, pilot):
    ref, gp, fields, reports, _, sta = inputs(h, pilot)
    cols, terrain, *_ = static(h, ref, gp, sta)
    with np.load(h / "withhold-97fcc84/grid.npz") as g:
        geo = geometry(g, meta["e"], meta["n"])
    probes = terrain[:, [CENTRE, -1]]
    for name, v in zip(("TPI_2000M", "TPI_500M", "DEM"), geo[:3], strict=True):
        k = gp.names.index("TOPO_" + name)
        np.testing.assert_allclose(probes[:, 0, list(cols).index(k)], v, atol=0.0005, rtol=0)
    values = evaluate(gp, fields, reports, cols, probes)
    np.testing.assert_allclose(values[..., 1], ref["gp"][: len(values)], atol=2e-5, rtol=0)
    return ref, geo, values[..., 0]


def variants(x, centre, weather, terrain):
    """Separate the change in the GP from the subsequent change in tree terrain."""
    if centre.shape != x.shape[:2] or not np.isfinite(centre).all():
        raise ValueError("misaligned cell mean")
    interim = x.copy()
    interim[..., 0] = centre
    cell = features(centre, weather, *terrain)
    for col in (0, 1, 5, 10):
        np.testing.assert_array_equal(cell[..., col], interim[..., col])
    return dict(point=x, gp_only=interim, cell=cell)


def score(ref, meta, forecasts):
    obs = ref["obs"]
    keep, full = calendar(2020, ref["ending"], obs)
    pair = np.isin(ref["ids"], ["PIL", "CHA"])
    masks = dict(
        **groups(ref["tpi"]),
        ground=(meta["sensor"] == [10, 0]).all(1),
        complete=keep,
        remaining=keep & ~pair,
        others=~pair,
    )
    rows, changes = [], []
    models = {k: ref[k] for k in ("hicar", "mlwind", "blend")} | forecasts
    for method, pred in models.items():
        for group, mask in [*masks.items(), *((s, ref["ids"] == s) for s in ref["ids"])]:
            rows.append(
                dict(
                    method=method,
                    group=group,
                    sites=mask.sum(),
                    **speed_metrics(obs[:, mask], pred[:, mask]),
                )
            )
    for name in ("all", "complete"):
        mask = masks[name]
        for test, control in [
            ("cell_scale", "cell_original"),
            ("cell_scale", "point_scale"),
            ("cell_scale", "blend"),
            ("cell_scale", "mlwind"),
            ("cell_scale", "hicar"),
        ]:
            change = paired_changes(
                full(obs)[:, mask],
                full(models[test])[:, mask],
                full(models[control])[:, mask],
                meta["e"][mask],
                meta["n"][mask],
                seed=2020,
            )
            changes.append(change.assign(group=name, trial=test, control=control))
    df = pd.DataFrame(rows)
    df.to_csv("scores.csv", index=False)
    pd.concat(changes).to_csv("changes.csv", index=False)
    print("monthly coverage", ref["ids"][keep], flush=True)
    print(
        df[df.group.isin(["all", "complete", "valley"]) & ~df.method.str.endswith("axis")]
        .round(4)
        .to_string(index=False)
    )


def run(h, mode):
    import sklearn

    print(sklearn.__version__, mode, flush=True)
    if mode not in ("pilot", "year"):
        raise ValueError("expected pilot or year")
    pilot = mode == "pilot"
    _, ids, when, x, y, z, geo, weather = setup(h, with_weather=True)
    _, meta = descriptors(h, ids, x, geo)
    ref, cell_geo, centre = replay(h, meta, pilot)
    point = read(h / "axis-3032bb7/development/axis-2020.npz", POINT)
    for k, expected in dict(
        ids=ids, ending=when, obs=ref["obs"], original=ref["directional"]
    ).items():
        np.testing.assert_array_equal(point[k], expected)
    np.testing.assert_array_equal(ref["ids"], ids)
    np.testing.assert_array_equal(ref["ending"], when)
    m = len(centre)
    print("checked GP replay", m, flush=True)
    out = {}
    for train, hold in blocks(when):
        rows = np.flatnonzero(hold[:m])
        if not len(rows):
            continue
        models, scale = fit(x, y, weather, train)
        fields = subset(weather, rows, slice(x.shape[1], None))
        for loc, predictors in variants(z[rows], centre[rows], fields, cell_geo).items():
            pred = apply_models(predictors, fields, models, scale)
            for name in WIDTH:
                if loc == "point":
                    np.testing.assert_array_equal(pred[name], point[name][rows])
                key = loc + "_" + name
                if key not in out:
                    out[key] = np.full(centre.shape, np.nan)
                out[key][rows] = pred[name]
    if not out or any(not np.isfinite(v).all() for v in out.values()):
        raise ValueError("missing predictions")
    data = dict(ending=when[:m], ids=ids, obs=ref["obs"][:m], centre=centre, **out)
    if not pilot:
        with np.load("../pilot/terrain.npz") as f:
            for k, v in data.items():
                np.testing.assert_array_equal(f[k], v if k == "ids" else v[:24])
        score(ref, meta, out)
    save(Path("terrain.npz"), **data)
    print("verified", m, "hours, point and terrain variants", flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
