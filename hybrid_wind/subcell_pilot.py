"""Replay 50 m GP and directional targets using the archived weather for each 250 m cell."""

from hashlib import sha256
from pathlib import Path
import os
import sys

import numpy as np

from .corridor import features
from .corridor_block import EXPOSURE
from .corridor_grid import TREES, exposure
from .corridor_patch import CASES, CHECKS, VARIANTS, predict_cells
from .corridor_stages import CASES as STORM
from .corridor_trees import evaluate
from .daily import sealed
from .daily_product import indices
from .holdout import MODEL, SOURCE
from .portable import Frozen
from .produce import digest
from .replay import save
from .season_sample import WAVES
from .subcell_extract import GRID, KEYS

PATCH = "2c77058c76aea846e226a9c8ccc2c833069ddcefaadff9bd633976d490cb801b"
EXTRACTS = "e76d7dae7e33ba215565e6c39ba9dc11e888aacabe89e8ba844da0b69df836f0"


def files(root, mode):
    if mode in ("storm", "controls"):
        cases, folder = (STORM, "check-6036246") if mode == "storm" else (CASES, "check-6036027")
        jobs = {}
        for day, record in cases.items():
            directory = root / "hybrid" / folder
            # The earlier patch run published a shared checksum table, not daily sidecars.
            path = sealed(directory, day) if mode == "storm" else directory / (day + ".npz")
            if not path.with_suffix(".npz.ready").is_file():
                raise ValueError("incomplete reference targets")
            if digest(path) != (record[-1] if mode == "storm" else CHECKS[day]):
                raise ValueError("changed reference targets")
            jobs[day] = (record[0], path)
        return jobs
    jobs = {}
    for days, job, reader in zip(WAVES, [6036515, 6036525], [6036521, 6036529], strict=True):
        for k, day in enumerate(days):
            jobs[day] = (job + k, sealed(root / f"hybrid/season-{reader + k}", day))
    if sha256("".join(digest(jobs[d][1]) for d in sorted(jobs)).encode()).hexdigest() != EXTRACTS:
        raise ValueError("changed seasonal extracts")
    days = sorted(jobs)[{"pilot": slice(None, 1), "rest": slice(1, None)}[mode]]
    return {day: jobs[day] for day in days}


def reference(day, s, a, cycle, weather, repo):
    np.testing.assert_array_equal(a["ids"], s["ids"])
    if day in CASES:
        with np.load(sealed(cycle, "posterior")) as p:
            station = repo / (str(p["inputs"][1]) + ".npz")
            if (
                list(p["inputs"][:4]) != [digest(weather), digest(station), MODEL, GRID]
                or p["sources_sha256"] != digest(cycle / "sources")
                or p["policy"] != "observed"
            ):
                raise ValueError("changed posterior")
            np.testing.assert_array_equal(s["variants"], VARIANTS)
            with np.load(station) as c:
                np.testing.assert_array_equal(p["context"], c["ids"])
                coords = dict(ids=a["ids"], e=a["e"], n=a["n"], excluded=c["excluded"])
            return (
                station,
                coords,
                p["context_count"],
                CASES[day][2],
                s["speed"][:, VARIANTS.index("all")],
            )
    for k in ("e", "n"):
        np.testing.assert_array_equal(a[k], s[k])
    src = s["recipe"].tolist()
    station = repo / (src[1] + ".npz")
    if src[:6] != [
        digest(weather),
        digest(station),
        MODEL,
        GRID,
        EXPOSURE,
        digest(cycle / "sources"),
    ]:
        raise ValueError("wrong weather or station package")
    return station, s, s["counts"], "table", s["targets"]


def fine_grid(a):
    fields = {k.upper(): a[k][:, 3:8, 3:8].reshape(-1, 25) for k in KEYS}
    fields["EASTING"] = np.tile(a["x"][:, 3:8], (1, 5))
    fields["NORTHING"] = np.repeat(a["y"][:, 3:8], 5, axis=1)
    return fields


class Probe:
    def __init__(self, fine):
        self.fine = fine
        self.hours = []

    def __call__(self, gp, context, mat, winds, terrain, trees):
        f = self.fine
        n = len(mat)
        batch = np.broadcast_to(mat[:, None], (n, 25, mat.shape[1])).copy()
        for k, v in f.items():
            col = gp.names.index("TOPO_" + k)
            np.testing.assert_array_equal(mat[:, col], v[:, 12])
            batch[:, :, col] = v
        col = gp.names.index("TOPO_model_elevation_difference")
        batch[:, :, col] += f["DEM"][:, 12, None] - f["DEM"]
        raw = gp.predict(context, batch.reshape(-1, len(gp.names)))[0].astype("f4")
        # Keep the 250 m skyline, wind direction and sector exposure fixed.
        subwinds = {k: np.repeat(v, 25, axis=1) for k, v in winds.items()}
        z = features(
            raw[None],
            subwinds,
            f["TPI_2000M"].ravel(),
            f["TPI_500M"].ravel(),
            f["DEM"].ravel(),
            np.repeat(terrain[-1], 25, axis=1),
        )
        corrected = evaluate(trees, z)[0].astype("f4")
        self.hours.append(np.stack([raw, corrected]).reshape(2, n, 25))


def run(root, mode):
    jobs = files(root, mode)
    days = sorted(jobs)
    repo = root / ("hybrid-" + SOURCE[:7])
    grid = root / "hybrid/withhold-6033154/grid.npz"
    trees = root / "hybrid-bf5839f/trees.npz"
    model = repo / (MODEL + ".npz")
    patch = sealed(root / "hybrid/terrain-6036595", "patch")
    if list(map(digest, [grid, trees, model, patch])) != [GRID, TREES, MODEL, PATCH]:
        raise ValueError("changed static inputs")
    gp = Frozen(model)
    with np.load(patch) as a, np.load(grid) as g, np.load(trees) as t:
        fine = fine_grid(a)
        post = dict(x=g["x"], y=g["y"], exposure_sha256=EXPOSURE)
        sx = exposure(post)
        for day in days:
            job, path = jobs[day]
            cycle = root / f"data/cycle-{job}"
            weather = sealed(cycle, "cycle")
            with np.load(path) as s:
                station, coords, counts, key, expected = reference(day, s, a, cycle, weather, repo)
                probe = Probe(fine)
                with np.load(weather) as w, np.load(station) as c:
                    np.testing.assert_array_equal(w["ending_utc"], s["ending_utc"])
                    np.testing.assert_array_equal(w["ids"], c["ids"])
                    post.update(context=c["ids"], context_count=counts)
                    j, i = indices(post, coords)
                    forecast, _ = predict_cells(
                        gp, w, c, g, post, t, key, j, i, sx, None, np.arange(24), probe=probe
                    )
                out = np.asarray(probe.hours)
                if out.shape != (24, 2, 48, 25) or not np.isfinite(out).all() or out.min() < 0:
                    raise ValueError("invalid targets")
                for values in (out[..., 12], forecast[:, VARIANTS.index("all")]):
                    np.testing.assert_allclose(values, expected, rtol=0, atol=2e-5)
                dest = Path(day + ".npz")
                save(
                    dest,
                    ids=s["ids"],
                    ending=s["ending_utc"],
                    targets=out,
                    source=digest(path),
                    patch=PATCH,
                    revision=os.environ["COORDINATOR_COMMIT"],
                    manifest=os.environ["DRIVER_SHA"],
                    hicar=os.environ["HICAR_COMMIT"],
                )
                print(
                    day,
                    digest(dest),
                    "centre errors",
                    abs(out[..., 12] - expected).max(axis=(0, 2)),
                    flush=True,
                )


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
