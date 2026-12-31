"""Matched annual point means for both transfer years, with pinned terrain runs."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional_transfer import CASES
from .daily import sealed
from .paired_years import common, means
from .produce import digest
from .dense_score import speed_metrics
from .strong_ranking import select_hours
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


AXIS = {
    2019: "07f575c837182a2528bc8a2d9f7305246795258db22e47624fbe5f4fb5cd737e",
    2023: "ad5d2ec5940b3127d9281885f9250485ed312a0a1f146df883459d721417e428",
}


def sensitivity(ids, tpi, obs, trial):
    """Post hoc influence of CHA and PIL. Rank within sites with known event counts."""
    peaks = np.isin(ids, ["CHA", "PIL"])
    if peaks.sum() != 2 or len(np.unique(ids)) != len(ids) or obs.shape[1] != len(ids):
        raise ValueError("missing or duplicate sites")
    groups = {"all": np.ones_like(peaks), "pair": peaks, "others": ~peaks, "valley": tpi < -50}
    rows = []
    valid = np.isfinite(obs)
    event = valid & (obs > 8)
    for name, pred in trial.items():
        if pred.shape != obs.shape or not np.isfinite(pred[valid]).all() or (pred[valid] < 0).any():
            raise ValueError("invalid speed")
        rank = select_hours(np.where(valid, pred, -1.0), event.sum(0))
        for group, mask in groups.items():
            rows.append(
                dict(
                    method=name,
                    group=group,
                    sites=mask.sum(),
                    rank_hits=(rank & event)[:, mask].sum(),
                    **speed_metrics(obs[:, mask], pred[:, mask]),
                )
            )
    return pd.DataFrame(rows)


def add_axis(h, year, data, valid, trial):
    path = h / f"axis-3032bb7/transfer/axis-{year}.npz"
    if not path.with_suffix(".npz.ready").is_file() or digest(path) != AXIS[year]:
        raise ValueError("changed axis experiment")
    obs = np.where(valid, data["obs"], np.nan)
    with np.load(path) as a:
        for name, expected in dict(
            ids=data["ids"], ending=data["ending_utc"], obs=obs, original=trial["original"]
        ).items():
            np.testing.assert_array_equal(a[name], expected)
        trial.update(scale=a["scale"], axis=a["axis"])
    scores = sensitivity(data["ids"], data["tpi"], obs, trial)
    scores.to_csv(f"sensitivity-{year}.csv", index=False)


def run(h, *, axis=False):
    old, a, x = annual(h, 2019)
    new, b, y = annual(h, 2023)
    if axis:
        add_axis(h, 2019, old, a, x)
        add_axis(h, 2023, new, b, y)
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
    if sys.argv[2:] not in ([], ["--axis"]):
        raise ValueError("expected input folder and optional --axis")
    run(Path(sys.argv[1]), axis=bool(sys.argv[2:]))
