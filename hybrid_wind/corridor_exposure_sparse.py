"""Hold 2020 weather and each quarter fit fixed and impose the 2005 station mask."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional import blocks
from .corridor_exposure import ARMS, descriptors, fit, predict
from .corridor_exposure_score import load, score, groups, calendar
from .corridor_score import setup
from .produce import digest
from .replay import save


def shifts(dense, early, mask):
    """Changes over all modelled hours, including those without a verification report."""
    if (
        dense.shape != early.shape
        or dense.ndim != 3
        or dense.shape[-1] != 2
        or mask.shape != (dense.shape[1],)
        or mask.dtype != bool
        or not mask.any()
        or not np.isfinite(dense + early).all()
    ):
        raise ValueError("invalid paired changes")
    diff = early[:, mask] - dense[:, mask]
    wind, events = diff.mean(0).T
    return dict(
        hourly_abs=np.mean(abs(diff[..., 0])),
        mean=wind.mean(),
        mean_abs=abs(wind).mean(),
        minimum=wind.min(),
        maximum=wind.max(),
        over01=(abs(wind) > 0.1).sum(),
        freq_pp=100 * events.mean(),
        freq_abs_pp=100 * abs(events).mean(),
        freq_min_pp=100 * events.min(),
        freq_max_pp=100 * events.max(),
    )


def run(h):
    base = load(h, "development", 2020)
    _, ids, when, x, y, test, geo = setup(h)
    learn, meta = descriptors(h, ids, x, geo)
    src = h / "network-width-1fbb78a/year.npz"
    if digest(src) != "e3ab7893dc241538805504ee44ff796e0a5b9522823ae99474f29d10a30573b7":
        raise ValueError("changed network replay")
    with np.load(src) as f:
        np.testing.assert_array_equal(ids, f["ids"])
        np.testing.assert_array_equal(ids, base["ids"])
        np.testing.assert_array_equal(when, f["ending_utc"][:-2])
        np.testing.assert_array_equal(when, base["ending"])
        np.testing.assert_array_equal(f["obs"][:-2], base["obs"])
        np.testing.assert_array_equal(test[..., 0], f["dated"][:-2, 0].astype("f4"))
        np.testing.assert_array_equal(test[..., 1], f["raw"][:-2])
        dense = f["dated_count"][:-2]
        sparse = f["early_count"][:-2]
        if (sparse < 10).any() or (sparse > dense).any():
            raise ValueError("bad station masks")
        print("reports", sparse.min(), sparse.max(), dense.min(), dense.max(), flush=True)
        changed = test.copy()
        changed[..., 0] = f["early"][:-2, 0]
    out = {k: np.full_like(base[k], np.nan) for k in ARMS}
    for i, (train, hold) in enumerate(blocks(when), 1):
        models, _ = fit(x, y, train, learn, f"Q{i}")
        full = predict(models, test[hold], meta)
        for k in ARMS:
            np.testing.assert_array_equal(full[k], base[k][hold])
        for k, val in predict(models, changed[hold], meta).items():
            out[k][hold] = val
    balanced, _ = calendar(2020, when, base["obs"])
    records = [
        dict(group=group, method=k, **shifts(base[k], out[k], mask))
        for group, mask in groups(base, balanced).items()
        for k in ARMS
    ]
    save(Path("early.npz"), ids=ids, ending=when, sparse=sparse, dense=dense, **out)
    pd.DataFrame(records).to_csv("shifts.csv", mode="x", index=False)
    for table, name in zip(score(base | out, 2020, "sparse"), ("scores", "changes"), strict=True):
        table.to_csv(name + ".csv", mode="x", index=False)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
