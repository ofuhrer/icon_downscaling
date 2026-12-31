"""How many strong reports could even a perfect choice of local blend weights hit?"""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .daily import sealed
from .hicar_atlas import replay
from .season_budget import read, THRESHOLD
from .season_score import point_series, ARCHIVED
from .season_sample import MONTHLY, REPLICATION, CONTINUOUS
from .terrain_support import SAMPLES

TEN = ("continuous-ten-041a755", "b2f432501d330c4d5f165a546c8bd5b8f9cf84834ef4f573c620b5c907d31392")


def limits(uv, mix, agl, scale, target, gp, center, raw):
    if (
        target.ndim != 2
        or any(
            k.shape != target.shape or not np.isfinite(k).all() or (k < 0).any()
            for k in (target, gp, center, raw)
        )
        or not np.isfinite(uv).all()
    ):
        raise ValueError("invalid hourly inputs")
    parts = uv, mix, agl, scale
    old = replay(*parts, target)
    speed = np.hypot(uv[:, 0], uv[:, 1])
    initial = (speed[1:] + speed[:-1]) / 2 / scale
    # The allowed target lies in the interval [low,high]. For each hour
    # the component update is affine, so the norm is convex in the target.
    low = np.minimum.reduce([gp, center, raw])
    high = np.maximum.reduce([gp, center, raw])
    if (target < low).any() or (target > high).any():
        raise ValueError("archived target outside speed range")
    update = np.maximum(replay(*parts, low), replay(*parts, high))
    if (old > update + 1e-9).any():
        raise ValueError("invalid endpoint bound")
    return dict(
        adjusted=old,
        background=initial,
        taper_only=np.maximum(old, initial),
        any_target=np.maximum(update, initial),
        scalar_max=np.maximum(high, initial),
    )


def check_day(folder, day, data, rows):
    path = sealed(folder, day)
    with np.load(path) as f, np.load(sealed(folder / "trace", day)) as t:
        from .produce import digest

        if t["site_sha"] != digest(path):
            raise ValueError("changed trace")
        for item in (f, t):
            np.testing.assert_array_equal(item["ids"], data["ids"])
            np.testing.assert_array_equal(item["ending_utc"], data["ending"][rows])
        np.testing.assert_array_equal(f["wind"].transpose(0, 2, 1), data["projected"][rows])
        np.testing.assert_array_equal(f["raw"], data["rea"][rows, :, 0])
        np.testing.assert_array_equal(f["targets"][:, 1], data["directional_cell"][rows])
        out = limits(
            t["uv"],
            t["mix"],
            t["agl"],
            t["scale"],
            t["target"],
            f["targets"][:, 0],
            f["targets"][:, 1],
            f["raw"],
        )
        for key in ("adjusted", "background"):
            np.testing.assert_allclose(out[key], data[key][rows, :, 0], atol=1e-9, rtol=0)
        return out


def inputs(h, label):
    if label == "ten":
        days = CONTINUOUS["week"] + tuple(sorted(ARCHIVED))
        folder, pin, year = "opening-results", TEN, 2019
    else:
        year = int(label)
        days, folder = {2019: (MONTHLY, "season-results"), 2023: (REPLICATION, "replica-results")}[
            year
        ]
        pin = SAMPLES[year]
    data = read(h / pin[0] / "sample.npz", pin[1])
    point = point_series(h, year)
    dates = np.array(sorted(days), dtype="datetime64[h]")
    ends = (dates[:, None] + np.arange(1, 25)).ravel()
    np.testing.assert_array_equal(data["ending"], ends)
    np.testing.assert_array_equal(data["ids"], point["ids"])
    index = np.searchsorted(point["ending"], ends)
    np.testing.assert_array_equal(point["ending"][index], ends)
    np.testing.assert_array_equal(point["obs"][index], data["obs"])
    parts = [
        check_day(h / folder, d, data, slice(i * 24, (i + 1) * 24))
        for i, d in enumerate(sorted(days))
    ]
    values = {k: np.concatenate([v[k] for v in parts]) for k in parts[0]}
    values.update(projected=data["projected"][..., 0], rea=data["rea"][..., 0])
    return data, point["tpi"], values, h / folder, sorted(days)


def run(h, label):
    data, tpi, values, _, _ = inputs(h, label)
    valley = tpi < -50
    sites = data["ids"]
    other = valley & ~np.isin(sites, ["VSMAD", "SLFFLU"])
    groups = dict(
        all=np.ones_like(valley),
        valley=valley,
        other=other,
        high=tpi > 50,
        **{k: sites == k for k in sites[valley]},
    )
    rows = []
    y = data["obs"]
    for name, cols in groups.items():
        good = np.isfinite(y) & cols
        strong = good & (y > THRESHOLD)
        for key, x in values.items():
            cross = x > THRESHOLD
            rows.append(
                dict(
                    group=name,
                    method=key,
                    n=good.sum(),
                    events=strong.sum(),
                    hits=(strong & cross).sum(),
                    false=(good & ~strong & cross).sum(),
                    excess=np.maximum(0, y[strong] - x[strong]).sum(),
                    pressure_only=(strong & ~cross & (values["projected"] > THRESHOLD)).sum(),
                )
            )
    frame = pd.DataFrame(rows)
    frame.to_csv("bound-" + label + ".csv", index=False, mode="x")
    print(
        label,
        frame.pivot(index="group", columns="method", values="hits")
        .assign(events=frame.groupby("group").events.first())
        .loc[["all", "valley", "high", "VSMAD", "SLFFLU", "other"]]
        .to_string(),
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
