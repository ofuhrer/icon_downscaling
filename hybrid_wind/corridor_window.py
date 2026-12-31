"""Run the frozen directional candidate on one retained 2019 day, outside the archive."""

from datetime import datetime
import os
from pathlib import Path
import sys

import numpy as np

from .corridor_grid import exposure
from .corridor_national import run
from .corridor_patch import predict_cells, VARIANTS
from .corridor_transfer import SELECTION
from .daily import sealed
from .daily_product import indices
from .holdout import MODEL, SOURCE
from .portable import Frozen
from .produce import digest
from .retain_holdout import HICAR
from .year_samples import key, manifest

STORM = "2019-01-09"
CONTROL = (
    "8222cb918878dcbe0eedc4428671fb5b76340691efdfd474a89735e718881566",
    "7566b2a896658825a954aeda23f6d73fd605fc99bdde494f78bd7ded2a7eaf1e",
)


def select(root, archive, day):
    date = datetime.strptime(day, "%Y-%m-%d")
    if date.year != 2019 or day != date.date().isoformat():
        raise ValueError("expected one 2019 day")
    selection = root / "hybrid/check-6035650/selection.json"
    if digest(selection) != SELECTION:
        raise ValueError("unverified 2019 selection")
    entries = manifest(selection)
    if day == STORM:
        if key(date) in entries:
            raise ValueError("private storm overlaps selection")
        archive = archive / "stream_pilot_v1/job-6035782"
        sample_sha, wind_sha = CONTROL
    else:
        sample_sha, wind_sha = entries[key(date)]
    folder = archive / "holdout_27e992e" / key(date)
    sample = sealed(folder, "sample")
    src = (folder / "sources").read_text().splitlines()
    if (
        digest(sample) != sample_sha
        or len(src) != 7
        or src[1:4] != [HICAR, day + "T00", "24"]
        or not all(t.isdigit() for t in src[4:6])
    ):
        raise ValueError("unverified national day")
    with np.load(sample) as f:
        if (
            f["product_sha"] != wind_sha
            or f["model_sha"] != MODEL
            or src[6].split(",") != list(f["ids"])
            or len(f["ids"]) != 48
        ):
            raise ValueError("wrong control or sites")
        np.testing.assert_array_equal(f["ending_utc"], np.datetime64(day, "h") + np.arange(1, 25))
    return (int(src[4]), int(src[5]), "table", wind_sha), sample


def compare_targets(sample, expected):
    actual = np.stack([sample["speed"], sample["conditional"]], axis=1)
    np.testing.assert_allclose(actual, expected, atol=2e-5, rtol=0)
    return np.abs(expected - actual).max(axis=(0, 2))


def project(root, archive, day, mode):
    case, reference = select(root, archive, day)
    cycle = root / f"data/cycle-{case[0]}"
    repo = root / ("hybrid-" + SOURCE[:7])

    def verify(ix, sample, j, i):
        post = sealed(cycle, "posterior")
        with (
            np.load(reference) as f,
            np.load(post) as p,
            np.load(sealed(cycle, "cycle")) as a,
            np.load(repo / (str(f["station_sha"]) + ".npz")) as c,
            np.load(root / "hybrid/withhold-6033154/grid.npz") as g,
            np.load(Path(os.environ["TREE_FILE"])) as m,
        ):
            if f["posterior_sha"] != digest(post) or f["station_sha"] != p["inputs"][1]:
                raise ValueError("different posterior")
            np.testing.assert_array_equal(f["ending_utc"][ix], sample["ending_utc"])
            np.testing.assert_array_equal(f["ids"], sample["ids"])
            np.testing.assert_array_equal(f["rea"][ix], sample["raw"])
            np.testing.assert_array_equal(indices(p, f), (j, i))
            np.testing.assert_array_equal(f["context_count"], p["context_count"])
            gp = Frozen(repo / (MODEL + ".npz"))
            values, _ = predict_cells(gp, a, c, g, p, m, "table", j, i, exposure(p), f["gp"], ix)
            error = compare_targets(sample, values[:, VARIANTS.index("all")])
            print("verified GP and correction at 48 sites", error, flush=True)

    run(root, day, mode, case=case, verify=verify)


if __name__ == "__main__":
    project(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:])
