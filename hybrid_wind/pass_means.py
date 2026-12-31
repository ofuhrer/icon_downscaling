"""Matched annual point means for both transfer years, with pinned terrain runs."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional_transfer import CASES
from .daily import sealed
from .paired_years import common, means
from .produce import digest
from .reference_scores import checked

PINS = {
    2019: "908bd48eeb4fd3977a43a60b45af67d743c970d1fd7b41e6b1bd92c1e24a27cb",
    2023: "7e0dd78ef7c9aa4cf4c12bc3aefdfd08a98c9b60f3a2c51919e022c6b313cc83",
}


def annual(h, year):
    source, folder, sha, *_ = CASES[year]
    path = h / f"pass-3fec7eb/transfer/pass-{year}.npz"
    if not path.with_suffix(".npz.ready").is_file():
        raise ValueError("unpublished station predictions")
    if digest(path) != PINS[year] or digest(sealed(h / folder, "sample")) != sha:
        raise ValueError("changed transfer data")
    d, _, valid = checked(h.parent, h / source / "inputs.npz", h / folder, "year", year)
    with np.load(path) as p:
        np.testing.assert_array_equal(p["ids"], d["ids"])
        np.testing.assert_array_equal(p["ending"], d["ending_utc"])
        np.testing.assert_array_equal(p["obs"], np.where(valid, d["obs"], np.nan))
        return d, valid, {k: p[k] for k in ("original", "opposite", "offset")}


def run(h):
    old, a, x = annual(h, 2019)
    new, b, y = annual(h, 2023)
    mask, keep = common(old, new, a, b)
    if keep.sum() != 23 or mask[:, keep].sum() != 199838:
        raise ValueError("changed matched support")
    frame = pd.DataFrame(
        dict(site=old["ids"][keep], hours=mask[:, keep].sum(0), tpi=old["tpi"][keep])
    )
    for year, data, trial in [(2019, old, x), (2023, new, y)]:
        vals = means(data, mask)
        for k, v in trial.items():
            w = v[: len(mask)]
            if not np.isfinite(w[mask]).all():
                raise ValueError("missing prediction")
            vals[k] = np.nanmean(np.where(mask, w, np.nan), axis=0, dtype=float)
        for k in ("obs", "mlwind", "station_rea", "dated_blend", *trial):
            frame[f"{k}_{year}"] = vals[k][keep]
    frame.to_csv("matched.csv", index=False)
    for k in ("mlwind", "station_rea", "dated_blend", *x):
        u, v = (frame[f"{k}_{year}"] - frame[f"obs_{year}"] for year in (2019, 2023))
        print(
            k,
            "MAE of means, MAE of change, persistent bias signs",
            round(abs(u).mean(), 5),
            round(abs(v).mean(), 5),
            round(abs(v - u).mean(), 5),
            int((u * v > 0).sum()),
        )


if __name__ == "__main__":
    run(Path(sys.argv[1]))
