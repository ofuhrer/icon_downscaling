"""Estimate a static response to the 2005 reporting pattern at non-test locations."""

from pathlib import Path
import sys
import numpy as np

from .conditional import blocks, HOUR
from .conditional_score import validate_training
from .corridor_grid import TREES
from .corridor_score import geometry
from .corridor import features
from .corridor_trees import evaluate
from .corridor_station_effect import NETWORK_MASK, WIDTH, NETWORK
from .flow_inputs import FIELDS
from .network_replay import matching_hours
from .network_transfer_score import PAIRS
from .produce import digest
from .replay import save
from .valley_exposure import ARCHIVE

COORDS = ("TOPO_EASTING", "TOPO_NORTHING", "TOPO_DEM", "TOPO_TPI_2000M", "TOPO_TPI_500M")


def design(a, g, context, ids):
    """Include only sites with a full horizon in the 250 m DEM."""
    other = a["context"]
    if (
        len(np.unique(other)) != 685
        or not set(context) <= set(other)
        or set(other) & set(a["ids"])
        or not set(ids) <= set(a["ids"])
    ):
        raise ValueError("incorrect split")
    east, north = [(a[k][0, : len(other)] - g[axis][0]) / 250 for k, axis in zip(COORDS[:2], "en")]
    use = np.flatnonzero((east >= 12) & (east < 1467) & (north >= 12) & (north < 1047))
    if len(use) != 489 or not set(context) <= set(other[use]):
        raise ValueError("missing anchors")
    idx = np.r_[use, len(other) + np.array([list(a["ids"]).index(k) for k in ids])]
    coord = np.column_stack([a[k][0, idx] for k in COORDS])
    return idx, coord, other[use], np.array([list(other[use]).index(k) for k in context])


def run(h, mode):
    network = h / "network20-ba07284"
    files = [
        h.parent / "sek2020/annual-context.npz",
        h.parent / "sek2020/grid.npz",
        network / "archive-mask.npz",
        network / "context-2020.npz",
        h / "network-width-1fbb78a/year.npz",
        h / "corridor-trees-304f6f7/trees.npz",
        h / "report-sensitivity-3346016/year.npz",
    ]
    if list(map(digest, files)) != [
        ARCHIVE["annual-context"],
        ARCHIVE["grid"],
        NETWORK_MASK,
        NETWORK,
        WIDTH,
        TREES,
        PAIRS,
    ]:
        raise ValueError("wrong 2020 input")
    _, gp = validate_training(h)
    with (
        np.load(files[0]) as a,
        np.load(files[1]) as g,
        np.load(files[2]) as m,
        np.load(files[3]) as c,
        np.load(files[4]) as w,
        np.load(files[5]) as t,
        np.load(files[6]) as p,
    ):
        ids = p["ids"]
        when = p["ending"]
        for f in (w, t):
            np.testing.assert_array_equal(ids, f["ids"])
        np.testing.assert_array_equal(m["context"], c["context"])
        first, second = matching_hours(m["ending"])
        first, second = first[:-2], second[:-2]
        np.testing.assert_array_equal(when, m["ending"][second])
        np.testing.assert_array_equal(when, w["ending_utc"][:-2])
        idx, coords, names, src = design(a, g, m["context"], ids)
        geo = geometry(g, a, idx)
        ix = np.arange(len(when))
        if mode == "pilot":
            ix = np.concatenate([np.flatnonzero(hold)[:24] for _, hold in blocks(when)])
        rows = (when[ix] - np.datetime64("2020-01-01T01")) // HOUR
        np.testing.assert_array_equal(c["ending"][rows], when[ix])
        np.testing.assert_array_equal(a["t"][rows], rows + 1)
        y = c["y"][rows]
        np.testing.assert_array_equal(m["active"][second[ix]], np.isfinite(y))
        sparse = np.where(m["active"][first[ix]], y, np.nan)
        x = np.empty((len(ix), len(idx), len(gp.names)), dtype="f4")
        for j, k in enumerate(gp.names):
            x[..., j] = np.broadcast_to(a[k], (8784, 768))[np.ix_(rows, idx)]
        if not np.isfinite(x).all():
            raise ValueError("missing predictors")
        weather = {k: x[..., gp.names.index("NWP_" + k)] for k in FIELDS}
        z = features(np.zeros(x.shape[:2]), weather, *geo)
        data = {}
        pilot = mode == "pilot"
        for key, obs in [("dated", y), ("early", sparse)]:
            np.testing.assert_array_equal(w[key + "_count"][ix], np.isfinite(obs).sum(1))
            ref = w[key][ix, 0]
            speed = p["dense" if key == "dated" else key][ix]
            raw = np.empty(x.shape[:2])
            for j, (mat, row) in enumerate(zip(x, obs, strict=True)):
                state = gp.condition(mat[src], row, "observed")
                raw[j, : len(names)] = gp.predict(state, mat[: len(names)])[0]
                raw[j, len(names) :] = gp.predict(state, mat[len(names) :])[0]
                if j % 2000 == 0:
                    print(key, j, flush=True)
            np.testing.assert_allclose(raw[:, len(names) :], ref, atol=1e-8, rtol=0)
            z[..., 0] = raw
            center = np.full_like(raw, np.nan)
            for q, (_, hold) in enumerate(blocks(when), 1):
                selected = hold[ix]
                center[selected] = evaluate((t[f"q{q}_offset"], t[f"q{q}_trees"]), z[selected])
            np.testing.assert_array_equal(speed, center[:, len(names) :])
            if not np.isfinite(center).all():
                raise ValueError("missing forecasts")
            result = np.stack([raw, center], axis=-1)
            if pilot:
                data[key] = result
            else:
                with np.load("pilot.npz") as prev:
                    np.testing.assert_array_equal(prev["names"], names)
                    np.testing.assert_array_equal(prev["ids"], ids)
                    pick = np.searchsorted(when, prev["ending"])
                    np.testing.assert_array_equal(when[pick], prev["ending"])
                    np.testing.assert_array_equal(result[pick], prev[key])
                data[key] = result.mean(0)
            print("matched", key, len(ix), len(names), len(ids), flush=True)
        save(
            Path(mode + ".npz"),
            names=names,
            ids=ids,
            src=src,
            ending=when[ix],
            coords=coords,
            **data,
        )


if __name__ == "__main__":
    if sys.argv[2] not in ("pilot", "year"):
        raise ValueError("expected pilot or year")
    run(Path(sys.argv[1]), sys.argv[2])
