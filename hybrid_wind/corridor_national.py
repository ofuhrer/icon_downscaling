"""National fully interpolated GP, bounded directional update and private speed envelope."""

from datetime import datetime
import json
import os
from pathlib import Path
import sys
from time import monotonic

import netCDF4 as nc
import numpy as np

from .conditional_grid import CASES, hours, replay
from .corridor_grid import prepare, STATIC, TREES
from .corridor_patch import CHECKS, smooth, VARIANTS
from .daily import sealed
from .envelope import store, NAMES, envelope
from .first_day import sector
from .history import predict
from .holdout import SOURCE, MODEL
from .joint import table_key
from .produce import digest
from .replay import save
from .retain_holdout import HICAR
from .spread import STEP


def interpolate(names, coarse, sx, h, *, workers=1):
    """Clamp the outer two child rows/columns, inside the unsupported rim."""
    y, x = np.indices(sx.shape[1:])
    data = {names[k][4:]: v[h] for k, v in coarse.items() if v.shape[1] != 1}
    shape = data["U_10M"].shape
    if sx.shape != (72, 4 * shape[0], 4 * shape[1]) or any(a.shape != shape for a in data.values()):
        raise ValueError("unexpected coarse and fine grid layout")
    coords = [(a - 1.5).clip(0, 4 * (n - 1)) / 4 for a, n in zip((y, x), shape)]
    fields = smooth(data, coords, workers=workers)
    result = {names.index("NWP_" + k): v for k, v in fields.items()}
    az = sector({"NWP_U_10M": fields["U_10M"], "NWP_V_10M": fields["V_10M"]})
    return result, sx[az, y, x]


def distribution(root, day, ix, *, case=None):
    cycle_id = (CASES[day] if case is None else case)[0]
    cycle = root / "data" / f"cycle-{cycle_id}"
    src = (cycle / "sources").read_text().splitlines()
    if len(src) != 6 or src[:4] != [SOURCE, HICAR, day + "T00", "24"] or src[-1] != MODEL:
        raise ValueError("unexpected weather input")
    data = sealed(cycle, "cycle")
    post = sealed(cycle, "posterior")
    station, model = [root / ("hybrid-" + SOURCE[:7]) / (k + ".npz") for k in src[4:]]
    grid = root / "hybrid/withhold-6033154/grid.npz"
    files = [data, station, model, grid]
    with np.load(post) as p, np.load(station) as s, np.load(Path(os.environ["TREE_FILE"])) as m:
        if (
            any(not f.with_suffix(".npz.ready").is_file() for f in files)
            or list(p["inputs"][:4]) != list(map(digest, files))
            or list(p["inputs"][1:4]) != [src[4], MODEL, STATIC]
            or not set(m["ids"]) <= set(s["excluded"])
            or set(m["ids"]) & set(s["ids"])
        ):
            raise ValueError("wrong station split or sources")
        identity = [
            *p["inputs"][:4],
            p["exposure_sha256"].item(),
            p["sources_sha256"].item(),
            "observed",
        ]
        from .joint import calibration

        sha, fit = calibration(datetime.fromisoformat(day))
        table = root / "hybrid-f65469e" / (sha + ".npz")
        key = table_key(p["ending_utc"], table, identity)
    with np.load(table) as z:
        result = predict(*files, width_hours=ix, correction=z[fit], weather_grid=interpolate)
    if list(result["identity"]) != identity:
        raise ValueError("GP inputs changed")
    recipe = json.dumps(
        dict(weather="all", source=key, trees=TREES, revision=os.environ["COORDINATOR_COMMIT"]),
        sort_keys=True,
    )
    return result, recipe


def check_targets(root, day, ix, sample):
    path = root / "hybrid/check-6036027" / (day + ".npz")
    if digest(path) != CHECKS[day] or not path.with_suffix(".npz.ready").is_file():
        raise ValueError("changed reference patches")
    with np.load(path) as f:
        np.testing.assert_array_equal(sample["ids"], f["ids"])
        np.testing.assert_array_equal(sample["ending_utc"], f["ending_utc"][ix])
        np.testing.assert_array_equal(f["variants"], VARIANTS)
        expected = f["speed"][ix, VARIANTS.index("all")]
        actual = np.stack([sample["speed"], sample["conditional"]], axis=1)
        np.testing.assert_allclose(actual, expected, atol=2e-5, rtol=0)
        print(
            "GP and tree maximum differences",
            np.abs(expected - actual).max(axis=(0, 2)),
            flush=True,
        )


def pack(work, result, j, i, recipe):
    (wind,) = (work / "result").glob("*.nc")
    sha = digest(wind)
    if wind.with_suffix(".nc.ready").read_text().strip() != sha:
        raise ValueError("wrong wind digest")
    path = work / "limits.nc"
    with np.load(work / "sample.npz") as sample, nc.Dataset(wind) as f:
        if sample["product_sha"] != sha or sample["weather"] != "all":
            raise ValueError("different wind")
        signature = json.dumps(
            dict(wind=sha, recipe=recipe, target=str(sample["target_sha"])), sort_keys=True
        )
        ix = np.arange(len(sample["ending_utc"]))
        first = store(path, f, ix, signature, result)
        second = store(path, f, ix, signature, result)
        if not first[0] or second[0] or first[-1] != second[-1]:
            raise ValueError("envelope retry failed")
        np.testing.assert_array_equal(first[1], second[1])
        data = {k: result[k][:, j, i] for k in ("conditional", "lower", "upper")}
        exact = np.stack(
            envelope(
                data["lower"].astype(float),
                data["upper"].astype(float),
                data["conditional"].astype(float),
                sample["trial_speed"],
            )
        )
        with nc.Dataset(path) as limits:
            bound = np.stack([np.stack([limits[name][k][j, i] for k in ix]) for name in NAMES])
        diff = (bound - exact) * np.array([-1.0, 1.0])[:, None, None]
        if not np.isfinite(diff).all() or diff.min() < -1e-10 or diff.max() > STEP + 1e-10:
            raise ValueError("invalid outward rounding")
        save(
            work / "evidence.npz",
            **data,
            bounds=bound,
            hashes=first[1],
            limits=first[-1],
            recipe=recipe,
            sample=digest(work / "sample.npz"),
            wind=sha,
        )
        print("verified envelope", len(ix), first[2], first[-1], flush=True)


def run(root, day, mode, *, case=None, verify=None):
    if (case is None) != (verify is None):
        raise ValueError("additional cases require independent cell verification")
    ix = hours(mode)
    start = monotonic()
    result, recipe = distribution(root, day, ix, case=case)
    print("inference seconds", monotonic() - start, flush=True)
    cells = []

    def prepare_target(root, date, subset):
        np.testing.assert_array_equal(subset, ix)
        bundle = prepare(
            root, date, subset, linear=True, alternative=(result["speed"], recipe), case=case
        )
        if verify is None:
            check_targets(root, day, ix, bundle[4])
        else:
            verify(ix, *bundle[4:])
        cells.extend(bundle[-2:])
        return bundle

    replay(
        root,
        day,
        mode,
        os.environ["COORDINATOR_COMMIT"],
        prepare_target=prepare_target,
        kind="bounded_trial",
    )
    pack(Path("."), result, *cells, recipe)


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
