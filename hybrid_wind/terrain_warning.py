"""Assess terrain representation and pressure-independent evidence for an upper-limit miss."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .interval_transfer import evaluate
from .produce import digest
from .score_pair import spatial_difference
from .season_budget import read
from .spread import STEP, FILL
from .terrain_support import SAMPLES

SITES = "6a7eaee6a3ffd7aae297982f204dd7e157c35585ce0d8c1bd52527860a8e3ab1"


def alternatives(upper, surface, background):
    if (
        upper.shape != surface.shape
        or upper.shape != background.shape
        or not np.isfinite(upper + surface + background).all()
        or np.minimum(surface, background).min() < 0
        or upper.min() < 0
    ):
        raise ValueError("invalid limits or wind")

    def widen(a):
        codes = np.ceil(a.astype(float) / STEP)
        if (codes >= FILL).any():
            raise ValueError("outside packed speed range")
        return np.maximum(upper, codes * STEP)

    return dict(
        current=upper,
        both=widen(np.minimum(surface, background)),
        surface=widen(surface),
        background=widen(background),
    )


def scores(y, lower, upper):
    if not np.isfinite(lower + upper).all() or np.any(upper < lower):
        raise ValueError("invalid envelope")
    return upper - lower + 20 * (np.maximum(y - upper, 0) + np.maximum(lower - y, 0))


def subsets(frame):
    flag = frame.cell.to_numpy() > 1
    high = frame.tpi.to_numpy() > 50
    valley = frame.tpi.to_numpy() < -50
    return dict(
        all=np.ones(len(frame), bool),
        flag=flag,
        other=~flag,
        high=high,
        high_flag=high & flag,
        high_other=high & ~flag,
        valley=valley,
        other_valley=valley & ~frame.site.isin(["VSMAD", "SLFFLU"]).to_numpy(),
    )


def check(h, year, frame):
    folder, sha = SAMPLES[year]
    d = read(h / folder / "sample.npz", sha)
    np.testing.assert_array_equal(frame.site, d["ids"])
    y = d["obs"]
    obs = np.isfinite(y)
    np.testing.assert_array_equal(obs.sum(0), frame.n)
    valid = (y >= d["lower"]) & (y <= d["upper"])
    np.testing.assert_array_equal(valid.sum(0), frame.covered)
    surface = d["rea"][..., 0]
    background = d["background"][..., 0]
    lo = d["lower"]
    hi = d["upper"]
    methods = alternatives(hi, surface, background)
    losses = {k: np.nanmean(scores(y, lo, trial), axis=0) for k, trial in methods.items()}
    out = []
    for group, mask in {**subsets(frame), **{name: d["ids"] == name for name in d["ids"]}}.items():
        if not mask.any():
            continue
        use = obs & mask
        event = use & (y > 8)
        miss = event & (d["projected"][..., 0] <= 8)
        for name, trial in methods.items():
            warning = use & (trial > hi)
            s = evaluate(y[use], lo[use], trial[use])
            pair = {}
            if mask.sum() >= 5 and name != "current":
                pair = spatial_difference(
                    frame.easting.to_numpy()[mask],
                    frame.northing.to_numpy()[mask],
                    np.zeros(mask.sum()),
                    losses[name][mask],
                    losses["current"][mask],
                )
                pair = {"delta_" + k: v for k, v in pair.items()}
            out.append(
                dict(
                    year=year,
                    group=group,
                    method=name,
                    sites=mask.sum(),
                    speed_mae=frame.mae.to_numpy()[mask].mean(),
                    annual_point_mae=frame.annual_point_mae.to_numpy()[mask].mean(),
                    **s,
                    events=event.sum(),
                    strong_inside=(event & (y >= lo) & (y <= trial)).sum(),
                    warn=warning.sum(),
                    warn_actual=(warning & (y > hi)).sum(),
                    restored=(use & (y > hi) & (y <= trial)).sum(),
                    missed_events=miss.sum(),
                    warned_misses=(warning & miss).sum(),
                    **pair,
                )
            )
    return pd.DataFrame(out)


def run(h):
    source = h / "support-ade2dd9/national/sites.csv"
    if digest(source) != SITES:
        raise ValueError("changed terrain comparison")
    frame = pd.read_csv(source)
    rows = []
    for year in SAMPLES:
        f = frame[frame.year == year]
        if len(f) != 48 or f.site.nunique() != 48 or not f.swiss.all():
            raise ValueError("unexpected station population")
        rows.append(check(h, year, f))
    result = pd.concat(rows)
    result.to_csv("alerts.csv", index=False)
    sub = result[
        result.group.isin(["all", "high", "valley"]) & result.method.isin(["current", "both"])
    ]
    print(
        sub[
            "year group method coverage width score events strong_inside warn warn_actual restored missed_events warned_misses".split()
        ]
        .round(4)
        .to_string(index=False)
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]))
