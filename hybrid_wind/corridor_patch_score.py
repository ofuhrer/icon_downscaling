"""Check patch targets against national fields and isolate the source of edge jumps."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional_grid import CASES
from .conditional_grid_score import reference
from .corridor_check import assess
from .increment_screen import TRACE, response
from .stage_score import align
from .corridor_domain import LINEAR_JOBS
from .corridor_grid import TREES
from .corridor_patch import VARIANTS
from .daily import sealed
from .produce import digest, bounded_target

CHECKS = {
    "2020-02-11": "05dec6a091b82868b853fff686d1d3b23a3e11239075dacb51deab97815b9273",
    "2020-07-15": "75e9a9b1737591008f36e739b606637aa7291ed4eb41d43164873c9824476ec4",
    "2023-01-01": "7371a2a19e1fbbd5e1e66fdaf73c898ba8641b0f68d2c836dae26d6862fed84f",
}


def run(h, folder):
    rows, edges = [], []
    trace = sealed(h / "stages-6034400", "sample")
    pilot = h / "corridor-6036023/2020-02-11.npz"
    if (
        digest(trace) != TRACE
        or digest(pilot) != "82d4778c74595603960ce967f7f1ea3845ffef152de05a2973813b241d59d027"
    ):
        raise ValueError("invalid trace or patch pilot")
    for day, job in LINEAR_JOBS.items():
        path = folder / (day + ".npz")
        if not path.with_suffix(".npz.ready").is_file() or digest(path) != CHECKS[day]:
            raise ValueError("unverified patch day")
        d = reference(h, day)
        with np.load(path) as p, np.load(sealed(h / f"corridor-{job}", "sample")) as ref:
            if (
                p["target"] != ref["target_sha"]
                or p["table"] != TREES
                or p["control"] != CASES[day][3]
            ):
                raise ValueError("different model")
            np.testing.assert_array_equal(p["variants"], VARIANTS)
            for k in ("ids", "ending_utc"):
                np.testing.assert_array_equal(p[k], d[k])
                np.testing.assert_array_equal(p[k], ref[k])
            a, e = p["speed"], p["edges"]
            if a.shape != (24, 3, 2, 48) or e.shape != (*a.shape, 4) or not np.isfinite(e).all():
                raise ValueError("wrong layout")
            if day == "2020-02-11":
                with np.load(pilot) as old:
                    for name in ("ending_utc", "speed", "edges"):
                        np.testing.assert_array_equal(old[name], p[name][1:2])
            np.testing.assert_array_equal(a[:, 0, 0], d["gp"])
            np.testing.assert_array_equal(a[:, 0, 1], ref["conditional"])
        gap = (e[..., 0] - e[..., 1:].mean(axis=-1)).mean(axis=-1)
        for k, name in enumerate(VARIANTS):
            for z, label in enumerate(("gp", "target")):
                x = gap[:, k, z]
                edges.append(
                    dict(
                        day=day,
                        model=label,
                        weather=name,
                        across=e[:, k, z, :, 0].mean(),
                        inside=e[:, k, z, :, 1:].mean(),
                        gap=x.mean(),
                        lower=int((x < gap[:, 0, z]).sum()),
                    )
                )

        def score(label, values):
            return assess(
                day,
                label,
                d["obs"],
                d["measured"],
                d["tpi"],
                dict(zip(VARIANTS, values, strict=True)),
            )

        rows.extend(score("gp", a[:, :, 0].swapaxes(0, 1)))
        rows.extend(score("target", a[:, :, 1].swapaxes(0, 1)))
        if day.startswith("2020"):
            with np.load(trace) as f:
                fixed = align(f, d)
            initial = fixed["initial"]
            slope = response(initial, fixed["adjusted"], d["gp"])
            speed = initial[..., 0]
            adjusted = []
            for k in range(3):
                goal = bounded_target(speed, a[:, k, 0], a[:, k, 1])
                adjusted.append(initial + slope * (goal - speed)[..., None])
            rows.extend(score("adjusted", adjusted))
    pd.DataFrame(rows).to_csv("scores.csv", mode="x", index=False)
    pd.DataFrame(edges).to_csv("edges.csv", mode="x", index=False)


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
