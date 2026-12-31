"""Test sensitivity to the two largest high-site deficits and report on 10 m installations."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .annual import paired_changes
from .corridor_events import PREDICTIONS
from .corridor_exposure_score import calendar, groups, load
from .dense_score import speed_metrics
from .produce import digest


def subsets(d, balanced):
    base = groups(d, balanced)
    if not np.array_equal(np.sort(d["ids"][base["high"] & ~base["high_other"]]), ["CHA", "COV"]):
        raise ValueError("missing influence sites")
    ground = base["ground"]
    if not np.array_equal(d["ids"][ground & base["high"]], ["CHA"]):
        raise ValueError("check 10 m high-site sample")
    return dict(
        ground=ground,
        ground_other=ground & (d["ids"] != "CHA"),
        balanced_ground=base["balanced_ground"],
        high=base["high"],
        high_other=base["high_other"],
    )


def run(h):
    scores, pairs = [], []
    for year in (2020, 2019, 2023):
        mode = "development" if year == 2020 else "transfer"
        d = load(h, mode, year)
        control = h / f"corridor-{mode}-8893511/predictions-{year}.npz"
        if digest(control) != PREDICTIONS[year]:
            raise ValueError("wrong controls")
        with np.load(control) as ref:
            for k in ("ids", "ending", "obs", "tpi"):
                np.testing.assert_array_equal(d[k], ref[k])
            models = {k: ref[k] for k in ("rea", "mlwind", "blend", "hicar") if k in ref}
        models.update(
            {k: d[k][..., 0] for k in ("original", "ten_m", "network", "skyline", "site")}
        )
        balanced, full = calendar(year, d["ending"], d["obs"])
        for label, use in subsets(d, balanced).items():
            y = d["obs"][:, use]
            for method, speed in models.items():
                scores.append(
                    dict(
                        year=year,
                        group=label,
                        sites=use.sum(),
                        method=method,
                        **speed_metrics(y, speed[:, use]),
                    )
                )
            for name in ("original", "blend", "mlwind"):
                change = paired_changes(
                    full(d["obs"])[:, use],
                    full(models["ten_m"])[:, use],
                    full(models[name])[:, use],
                    d["e"][use],
                    d["n"][use],
                    seed=year,
                )
                pairs.append(change.assign(year=year, group=label, control=name))
        print(year, "10 m and high-site comparison complete", flush=True)
    pd.DataFrame(scores).to_csv("scores.csv", index=False, mode="x")
    pd.concat(pairs).to_csv("changes.csv", index=False, mode="x")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
