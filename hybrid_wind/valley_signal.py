"""Test wind evidence aloft where none of the four local surface values crosses 8 m/s."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .daily import sealed
from .produce import digest
from .season_budget import THRESHOLD
from .valley_ceiling import inputs
from .valley_levels import LEVELS


def levels(folder, sources, day):
    site = sealed(sources, day)
    file = sealed(folder, day)
    with np.load(site) as f, np.load(file) as d:
        if d["site_sha"] != digest(site) or d["weather"] != f["recipe"][0]:
            raise ValueError("unmatched weather")
        np.testing.assert_array_equal(d["ids"], f["ids"])
        np.testing.assert_array_equal(d["levels"], LEVELS)
        np.testing.assert_array_equal(d["ending"], f["ending_utc"])
        uv = d["uv"]
        if uv.shape != (24, 48, 3, 2) or not np.isfinite(uv).all():
            raise ValueError("incomplete level series")
        return uv


def counts(obs, ceiling, uv):
    if (
        obs.shape != ceiling.shape
        or uv.shape != (*obs.shape, 3, 2)
        or not np.isfinite(ceiling).all()
        or not np.isfinite(uv).all()
    ):
        raise ValueError("incomplete physical inputs")
    use = (ceiling <= THRESHOLD) & np.isfinite(obs)
    event = use & (obs > THRESHOLD)
    surface, lowest, upper = np.moveaxis(np.hypot(uv[..., 0], uv[..., 1]), -1, 0)
    selectors = dict(
        interpolated=surface,
        ml80=lowest,
        ml71=upper,
        half71=0.5 * upper,
        both=np.minimum(lowest, upper),
        either=np.maximum(lowest, upper),
    )
    return [
        dict(
            level=key,
            cases=use.sum(),
            events=event.sum(),
            hits=(event & (value > THRESHOLD)).sum(),
            false=(use & ~event & (value > THRESHOLD)).sum(),
        )
        for key, value in selectors.items()
    ]


def run(h, folder):
    if (
        digest(sealed(folder, "2019-01-01"))
        != "761764d5cae924533768a612da52409874528e24d1d6ef8d2a4f6b417840e783"
    ):
        raise ValueError("different pilot")
    rows = []
    for label in ("ten", "2019", "2023"):
        data, tpi, values, sources, days = inputs(h, label)
        uv = np.concatenate([levels(folder, sources, d) for d in days])
        ids = data["ids"]
        valley = tpi < -50
        groups = dict(
            all=np.ones_like(valley),
            high=tpi > 50,
            valley=valley,
            other=valley & ~np.isin(ids, ["VSMAD", "SLFFLU"]),
            **{name: ids == name for name in ids[valley]},
        )
        for name, col in groups.items():
            results = counts(data["obs"][:, col], values["scalar_max"][:, col], uv[:, col])
            rows.extend(dict(period=label, group=name, **r) for r in results)
    frame = pd.DataFrame(rows)
    frame.to_csv("levels.csv", mode="x", index=False)
    print(frame.query("group=='valley'").to_string(index=False))


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
