"""Extract held-out cells from closed directional products and rebuild the inexpensive control."""

from datetime import datetime
import os
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .boundary import GRID
from .corridor_block import EXPOSURE
from .corridor_grid import exposure, TREES
from .corridor_patch import predict_cells, VARIANTS
from .corridor_stream_audit import check, receipt
from .daily import sealed
from .daily_product import indices
from .edges import compare
from .holdout import SOURCE
from .portable import Frozen
from .produce import digest, HOUR, START
from .replay import save
from .year_samples import StationBounds

PAIR = (
    "2a1b37129ceb5843d0620fc6c3ed4a95eac7ba98",
    "319ceb03c7d31116809314b0e710296fa095b89f11aa0028171524a8024a8e95",
)
NEW = (
    "4313d4ad279bc24d1536b47ab3e1aeef9978ab8e",
    "7f16b733c24daa91942d8e0970ea27323e9f6cb7d6a8ae6f7aaf5e63047ff99b",
)


def join(prior, current, *, revisions=(PAIR[0], NEW[0])):
    """Allow a driver change between the checked replay and the new forecast."""
    (old, a), past = prior
    (new, b), future = current
    if (
        (a[0], b[0]) != revisions
        or a[1:] != b[1:]
        or (
            old["first_hour"] + 24 != new["first_hour"]
            or old["inputs"][25] != new["inputs"][1]
            or old["inputs"][0] != new["inputs"][0]
            or old["inputs"][-3:] != new["inputs"][-3:]
            or any(
                m["hours"] != 24 or m["kind"] != "bounded_trial" or m["forcing"] != "direct"
                for m in (old, new)
            )
        )
    ):
        raise ValueError("changed grid, time or 3D forcing at midnight")
    compare(past, future)


def extract(root, archive, job, day, *, pin=None):
    rev, sha = pin if pin is not None else (NEW if day == "2019-01-10" else PAIR)
    folder = archive / f"job-{job}"
    rec, wind, _ = receipt(folder, day, rev, sha)
    cycle = root / f"data/cycle-{job}"
    target = root / f"hybrid/block-{job}/target.npz"
    weather = sealed(cycle, "cycle")
    src = rec["recipe"]
    repo = root / ("hybrid-" + SOURCE[:7])
    station, model = [repo / (s + ".npz") for s in src[1:3]]
    grid = root / "hybrid/withhold-6033154/grid.npz"
    trees = Path(os.environ["TREE_FILE"])
    geo = root / "sek2020_v1/grid.npz"
    if (
        list(map(digest, (weather, station, model, grid))) != src[:4]
        or src[4:6] != [EXPOSURE, digest(cycle / "sources")]
        or digest(geo) != GRID
        or digest(trees) != TREES
    ):
        raise ValueError("changed candidate inputs")
    ends = np.datetime64(day, "h") + np.arange(1, 25)
    with (
        np.load(geo) as b,
        np.load(weather) as a,
        np.load(station) as c,
        np.load(grid) as g,
        np.load(trees) as m,
        np.load(target) as t,
    ):
        ids = m["ids"]
        keep = np.isin(b["sites"], ids)
        np.testing.assert_array_equal(b["sites"][keep], ids)
        np.testing.assert_array_equal(a["ids"], c["ids"])
        np.testing.assert_array_equal(t["context"], c["ids"])
        np.testing.assert_array_equal(t["ending_utc"], ends)
        np.testing.assert_array_equal(a["ending_utc"], ends)
        np.testing.assert_array_equal(t["recipe"], src)
        if len(ids) != 48 or len(set(ids)) != 48 or len(set(c["ids"])) != 121:
            raise ValueError("wrong split")
        coords = dict(ids=ids, e=b["sx"][keep], n=b["sy"][keep], excluded=c["excluded"])
        post = dict(
            context=t["context"],
            x=g["x"],
            y=g["y"],
            exposure_sha256=EXPOSURE,
            context_count=t["context_count"],
        )
        j, i = indices(post, coords)
        forecasts, _ = predict_cells(
            Frozen(model), a, c, g, post, m, "table", j, i, exposure(post), None, np.arange(24)
        )
        pred = forecasts[:, VARIANTS.index("all")]
        gp = forecasts[:, VARIANTS.index("replicated"), 0]
        actual = np.stack([t["speed_m_s"][:, j, i], t["conditional"][:, j, i]], axis=1)
        np.testing.assert_allclose(actual, pred, atol=2e-5, rtol=0)
        print(day, "GP and tree differences", abs(actual - pred).max(axis=(0, 2)), flush=True)
        parent = len(c["ids"]) + (j // 4) * 370 + i // 4
        raw, u, v = [a["NWP_" + k + "_10M_AV"][:, parent] for k in ("WSPEED", "U", "V")]
        np.testing.assert_allclose(raw, np.hypot(u, v), atol=1e-6)
        counts = t["context_count"]
    capture = StationBounds((j, i), dict(ids=ids, ending_utc=ends))
    result = check(folder, day, rev, sha, capture=capture)
    meta = result[0][0]
    if (
        meta["first_hour"] != 1 + (datetime.fromisoformat(day) - START) // HOUR
        or meta["kind"] != "bounded_trial"
        or meta["hours"] != 24
        or meta["inputs"][26] != digest(target)
    ):
        raise ValueError("unmatched candidate")
    np.testing.assert_array_equal(counts, meta["context_count"])
    with nc.Dataset(wind) as w:
        np.testing.assert_array_equal(field(w["station_support"])[j, i], np.ones(len(ids)))
        wind_values = np.array(
            [[field(w[k], h)[j, i] for k in ("speed", "u", "v")] for h in range(24)]
        )
    bounds = np.stack(capture.hours, axis=1)
    if np.any((bounds[0] > wind_values[:, 0]) | (bounds[1] < wind_values[:, 0])):
        raise ValueError("station bounds inconsistent")
    save(
        Path(day + ".npz"),
        **coords,
        ending_utc=ends,
        counts=counts,
        wind=wind_values,
        limits=bounds,
        gp=gp,
        raw=raw,
        u=u,
        v=v,
        targets=actual,
        product_sha=rec["wind"],
        limits_sha=rec["limits"],
        recipe=src,
        revision=rev,
        manifest=sha,
    )
    return result


if __name__ == "__main__":
    root, archive = map(Path, sys.argv[1:3])
    days = sys.argv[3:]
    if len(days) not in (1, 2):
        raise ValueError("expected replay, optionally followed by new day")
    first = extract(root, archive, days[0], "2019-01-09")
    if len(days) == 2:
        second = extract(root, archive, days[1], "2019-01-10")
        join(first, second)
        print("verified 9–10 January forcing and predictor join across driver change")
