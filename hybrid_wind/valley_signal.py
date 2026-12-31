"""Test wind evidence aloft where none of the four local surface values crosses 8 m/s."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .daily import sealed
from .produce import digest
from .season_budget import THRESHOLD, read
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


def annual(h):
    """Separate station-coordinate check. HICAR is available in 2020 only."""
    from .corridor_events import PREDICTIONS
    from .valley_flow import winds

    rows = []
    for year, sha in PREDICTIONS.items():
        split = "development" if year == 2020 else "transfer"
        p = read(h / f"corridor-{split}-8893511/predictions-{year}.npz", sha)
        _, _, a, b = winds(h, year, p)
        upper = np.hypot(a, b)
        surface = np.maximum.reduce([p[k] for k in ("gp", "directional", "rea", "mlwind")])
        if not np.isfinite(surface + upper).all():
            raise ValueError("missing speed series")
        masks = gap_counts(p["obs"], surface, upper, p.get("hicar"))
        for i, site in enumerate(p["ids"]):
            if p["tpi"][i] < -50:
                rows.append(
                    dict(year=year, site=site, **{k: v[:, i].sum() for k, v in masks.items()})
                )
    frame = pd.DataFrame(rows)
    frame.to_csv("annual.csv", index=False, mode="x")
    print(
        frame.assign(pair=frame.site.isin(["VSMAD", "SLFFLU"]))
        .groupby(["year", "pair"])
        .sum(numeric_only=True, min_count=1)
        .to_string()
    )


def gap_counts(obs, surface, upper, hicar=None):
    if (
        obs.shape != surface.shape
        or obs.shape != upper.shape
        or not np.isfinite(surface + upper).all()
    ):
        raise ValueError("invalid station controls")
    valid = np.isfinite(obs)
    strong = valid & (obs > THRESHOLD)
    missed = strong & (surface <= THRESHOLD)
    quiet = missed & (upper <= THRESHOLD)
    flags = dict(
        reports=valid,
        strong=strong,
        surface_gap=missed,
        also_aloft=quiet,
        upper_false=valid & ~strong & (surface <= THRESHOLD) & (upper > THRESHOLD),
    )
    if hicar is not None:
        if hicar.shape != obs.shape or not np.isfinite(hicar[valid]).all():
            raise ValueError("missing HICAR counterpart")
        flags.update(
            hicar_recovers=quiet & (hicar > THRESHOLD),
            hicar_false=valid
            & ~strong
            & (surface <= THRESHOLD)
            & (upper <= THRESHOLD)
            & (hicar > THRESHOLD),
        )
    return flags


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
    if sys.argv[2] == "annual":
        annual(Path(sys.argv[1]))
    else:
        run(Path(sys.argv[1]), Path(sys.argv[2]))
