"""Paired, calendar-aligned evaluation of the wind exposure experiments."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .annual import paired_changes
from .corridor_events import compare, metrics
from .corridor_exposure import ARMS, check, controls
from .dense_score import speed_metrics
from .produce import digest
from .verification_plan import annual_sets

FILES = {
    ("development", 2020): "79fac391618ba61b916296d1c48789bab32e5f629535bf3c57bd15cb604390ee",
    ("transfer", 2019): "1edc772e3193f48bfecaf123301b7b102bcd159f6f3770b358594c226d243035",
    ("transfer", 2023): "f8e988d55e70884e570a76262088e48ee56e0f4cf8a4c7bf9897ff0bac1dc28f",
    ("buffer", 2019): "5e5973e73eee45e8fba2d9b53b2e6f403145f7f09ff91272a20bcd56da9effd8",
    ("buffer", 2023): "2116b4f62dd0a7d2230313d54668894aca0d5bd62fd4c38e634c9cc148f7f6a5",
    ("pilot", 2020): "e75cc9bfaca7c0c21d1622ba4584d42cf16bfd110cc6c2278952f6af2c05dd1e",
}


def load(h, mode, year):
    name = "pilot" if mode == "pilot" else f"exposure-{year}"
    path = h / f"mast-{mode}-a623b4f" / (name + ".npz")
    if not path.with_suffix(".npz.ready").is_file() or digest(path) != FILES[mode, year]:
        raise ValueError("wrong experiment")
    with np.load(path) as a:
        result = dict(a)
    if mode == "development":
        first = load(h, "pilot", 2020)
        q1 = (result["ending"] - np.timedelta64(1, "h")) < np.datetime64("2020-04-01")
        for k, v in result.items():
            np.testing.assert_array_equal(first[k], v[q1] if k in ("ending", "obs", *ARMS) else v)
    return result


def calendar(year, when, y):
    hours = np.arange(f"{year}-01-01T01", f"{year + 1}-01-01T01", dtype="datetime64[h]")
    ix = np.searchsorted(hours, when)
    if (
        len(ix) != len(y)
        or np.any(ix >= len(hours))
        or np.any(np.diff(ix) <= 0)
        or not np.array_equal(hours[ix], when)
    ):
        raise ValueError("misaligned timestamps")

    def full(v):
        a = np.full((len(hours), y.shape[1]), np.nan)
        a[ix] = v
        return a

    balanced = annual_sets(hours, np.isfinite(full(y)))[1]
    return balanced, full


def groups(d, balanced):
    high = d["tpi"] > 50
    smn = d["smn"]
    ground = (d["mast"] == [10, 0]).all(1)
    return dict(
        all=np.ones_like(high),
        high=high,
        high_smn=high & smn,
        high_partner=high & ~smn,
        high_other=high & ~np.isin(d["ids"], ["CHA", "COV"]),
        valley=d["tpi"] < -50,
        ground=ground,
        balanced=balanced,
        balanced_ground=ground & balanced,
    )


def score(d, year, mode):
    ids, y, times = d["ids"], d["obs"], d["ending"]
    balanced, full = calendar(year, times, y)
    masks = groups(d, balanced)
    masks.update({site: ids == site for site in ids})
    e, n = d["e"], d["n"]
    data = []
    pairs = []
    for method in ARMS:
        speed, p = d[method].transpose(2, 0, 1)
        for group, use in masks.items():
            if not use.any():
                continue
            obs = y[:, use]
            prob = metrics(obs, p[:, use])
            data.append(
                dict(
                    method=method,
                    group=group,
                    sites=use.sum(),
                    events=prob["events"],
                    expected=prob["expected"],
                    brier=prob["site_brier"],
                    frequency_pp=prob["frequency_mae"],
                    **speed_metrics(obs, speed[:, use]),
                )
            )
        if method != "original":
            ref, base = d["original"].transpose(2, 0, 1)
            wind = paired_changes(full(y), full(speed), full(ref), e, n, seed=year)
            changes = compare(y, p, base, e, n, year, times)
            pairs.append(pd.concat([wind, changes]).assign(method=method))
    return [frame.assign(year=year, mode=mode) for frame in (pd.DataFrame(data), pd.concat(pairs))]


def run(h):
    tables = []
    for mode, year in FILES:
        if mode == "pilot":
            continue
        d = load(h, mode, year)
        _, y, ref = controls(
            h, year, d["ids"], d["ending"], dict(d, sensor=d["mast"]), mode == "buffer"
        )
        np.testing.assert_array_equal(d["obs"], y)
        check(d, ref, d["mast"])
        if mode == "buffer":
            standard = load(h, "transfer", year)
            for k in ("ids", "obs", "ending", "e", "n", "mast", "tpi", "smn"):
                np.testing.assert_array_equal(d[k], standard[k])
        tables.append(score(d, year, mode))
        print(year, mode, "verified", flush=True)
    for file, values in zip(("scores", "changes"), zip(*tables), strict=True):
        pd.concat(values).to_csv(file + ".csv", mode="x", index=False)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
