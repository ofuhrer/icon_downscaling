"""Repeat the GP and directional targets at station cells of the frozen 2019 sample."""

import os
from pathlib import Path
import sys

import numpy as np

from .corridor_grid import STATIC, TREES, exposure
from .corridor_patch import predict_cells, VARIANTS
from .daily import sealed
from .daily_product import indices
from .holdout import MODEL, SOURCE
from .portable import Frozen
from .produce import digest
from .replay import save
from .retain_holdout import HICAR
from .year_samples import available, key

SELECTION = "1f3aa9e206eab25cdb629b53f191ca646293e517ecce530390998894f296b6c0"


def run(root, archive, mode):
    selection = root / "hybrid/check-6035650/selection.json"
    grid = root / "hybrid/withhold-6033154/grid.npz"
    trees = Path(os.environ["TREE_FILE"])
    repo = root / ("hybrid-" + SOURCE[:7])
    model = repo / (MODEL + ".npz")
    if list(map(digest, (selection, grid, trees, model))) != [
        SELECTION,
        STATIC,
        TREES,
        MODEL,
    ] or mode not in {"pilot", "selection"}:
        raise ValueError("changed verification design or model")
    days = available(selection)
    if len(days) != 47:
        raise ValueError("incomplete selection")
    if mode == "pilot":
        days = days[:1]
    gp = Frozen(model)
    with np.load(trees) as m, np.load(grid) as loaded:
        g = {k: loaded[k] for k in loaded.files if k.startswith("TOPO_") or k in ("x", "y")}
        ids = m["ids"]
        result = []
        dates = []
        stamps = []
        for date, sample_sha, wind_sha in days:
            name = date.isoformat(timespec="hours")
            folder = archive / "holdout_27e992e" / key(date)
            src = (folder / "sources").read_text().splitlines()
            sample = sealed(folder, "sample")
            if (
                digest(sample) != sample_sha
                or len(src) != 7
                or src[1:4] != [HICAR, name, "24"]
                or not src[4].isdigit()
                or src[6].split(",") != list(ids)
            ):
                raise ValueError("unverified daily reference")
            cycle = root / "data" / ("cycle-" + src[4])
            weather = sealed(cycle, "cycle")
            post = sealed(cycle, "posterior")
            with np.load(sample) as ref, np.load(post) as p, np.load(weather) as a:
                stations = str(ref["station_sha"])
                path = repo / (stations + ".npz")
                if (
                    (cycle / "sources").read_text().splitlines()
                    != [SOURCE, HICAR, name, "24", stations, MODEL]
                    or digest(post) != ref["posterior_sha"]
                    or digest(path) != stations
                    or ref["product_sha"] != wind_sha
                    or ref["model_sha"] != MODEL
                    or p["policy"] != "observed"
                    or p["sources_sha256"] != digest(cycle / "sources")
                    or list(p["inputs"][:4]) != [digest(weather), stations, MODEL, STATIC]
                ):
                    raise ValueError("weather or observation binding changed")
                for k in ("x", "y"):
                    np.testing.assert_array_equal(g[k], p[k])
                np.testing.assert_array_equal(ref["ids"], ids)
                np.testing.assert_array_equal(ref["ending_utc"], a["ending_utc"])
                np.testing.assert_array_equal(ref["ending_utc"], p["ending_utc"])
                np.testing.assert_array_equal(ref["context_count"], p["context_count"])
                j, i = indices(p, ref)
                if not result:
                    sx = exposure(p)
                    sx_sha = str(p["exposure_sha256"])
                if p["exposure_sha256"] != sx_sha:
                    raise ValueError("exposure changed")
                with np.load(path) as c:
                    np.testing.assert_array_equal(c["ids"], p["context"])
                    np.testing.assert_array_equal(c["ids"], a["ids"])
                    if not set(ids) <= set(c["excluded"]) or len(set(c["ids"])) != 121:
                        raise ValueError("invalid withheld network")
                    values, _ = predict_cells(
                        gp, a, c, g, p, m, "table", j, i, sx, ref["gp"], np.arange(24)
                    )
                result.append(values)
                dates.append(a["ending_utc"])
                stamps.append(sample_sha)
                print(name, "matched 24 hours", flush=True)
        save(
            Path("transfer.npz"),
            speed=np.concatenate(result),
            ids=ids,
            ending_utc=np.concatenate(dates),
            samples=stamps,
            variants=VARIANTS,
            selection=SELECTION,
            table=TREES,
            model=MODEL,
            revision=os.environ["COORDINATOR_COMMIT"],
        )


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
