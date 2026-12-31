"""Replay all 20 reporting masks with identical station weather on matched calendar hours."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional import blocks, HOUR
from .corridor_score import setup
from .corridor_exposure_score import load
from .corridor_station_effect import NETWORK_MASK, EARLY, NETWORK, WIDTH
from .corridor_grid import TREES
from .corridor_trees import evaluate
from .network_replay import inputs
from .network_transfer import standard
from .point_year import CALENDAR
from .produce import digest
from .reconcile import calendar
from .replay import save

YEARS = np.arange(2005, 2025)


def validate(months, mask):
    schedule = months / "days.jsonl"
    if digest(schedule) != CALENDAR:
        raise ValueError("unexpected archive calendar")
    rows = calendar(schedule)
    active = mask["active"]
    dates = mask["ending"]
    np.testing.assert_array_equal(
        dates, np.arange("2005-01-01T01", "2025-01-01T01", dtype="datetime64[h]")
    )
    if active.shape != (len(dates), 121) or active.dtype != bool:
        raise ValueError("wrong network")
    seen = set()
    for i, r in enumerate(rows):
        daily = active[24 * i : 24 * (i + 1)].sum(1)
        if (r["mask_sha"], r["min_reports"], r["max_reports"]) != (
            NETWORK_MASK,
            daily.min(),
            daily.max(),
        ):
            raise ValueError("changed daily network")
        file = months / r["stations"]
        if file in seen:
            continue
        if digest(file) != r["stations_sha"] or not file.with_suffix(".npz.ready").is_file():
            raise ValueError("unexpected monthly package")
        with np.load(file) as f:
            np.testing.assert_array_equal(mask["context"], f["ids"])
            ix = np.flatnonzero((dates - HOUR).astype("datetime64[M]") == np.datetime64(file.stem))
            np.testing.assert_array_equal(dates[ix], f["ending_utc"])
            np.testing.assert_array_equal(active[ix], np.isfinite(f["y"]))
        seen.add(file)
    if len(seen) != 240:
        raise ValueError("incomplete monthly validation")
    print("verified 240 station packages and", len(dates), "masks", flush=True)


def calendar_rows(ending, when, year):
    """Align by UTC interval start. All masks use the same non-leap calendar."""
    if year not in YEARS or len(when) != 8758 or np.any(np.diff(when) <= np.timedelta64(0, "h")):
        raise ValueError("unexpected fixed weather hours")
    starts = (when - HOUR).astype("datetime64[h]")
    reference = np.arange("2020-01-01T00", "2020-12-31T22", dtype="datetime64[h]")
    np.testing.assert_array_equal(
        starts, reference[reference.astype("datetime64[D]") != np.datetime64("2020-02-29")]
    )
    days = starts.astype("datetime64[D]")
    date = days.astype("datetime64[M]") + np.timedelta64((int(year) - 2020) * 12, "M")
    shifted = (
        date.astype("datetime64[D]")
        + (days - days.astype("datetime64[M]").astype("datetime64[D]"))
        + (starts - days)
        + HOUR
    )
    i = np.searchsorted(ending, shifted)
    np.testing.assert_array_equal(ending[i], shifted)
    return i


def summarize(values):
    """Annual means on a fixed calendar. Slope measures reporting sensitivity only."""
    if values.ndim != 2 or len(values) != len(YEARS) or not np.isfinite(values).all():
        raise ValueError("missing mask year")
    delta = np.diff(values, axis=0)
    worst = np.argmax(abs(delta), axis=0)
    t = YEARS - YEARS.mean()
    return dict(
        first5=values[:5].mean(0),
        last5=values[-5:].mean(0),
        span=np.ptp(values, axis=0),
        step=delta[worst, np.arange(len(worst))],
        step_year=YEARS[1:][worst],
        per_decade=10 * t @ values / (t @ t),
    )


def run(h, fixed=False):
    network = h / "network20-ba07284"
    early = h / "mast-sparse-f27be6d/early.npz"
    trees = h / "corridor-trees-304f6f7/trees.npz"
    width = h / "network-width-1fbb78a/year.npz"
    if list(
        map(
            digest,
            (network / "archive-mask.npz", network / "context-2020.npz", early, trees, width),
        )
    ) != [NETWORK_MASK, NETWORK, EARLY, TREES, WIDTH]:
        raise ValueError("changed station mask or control")
    dense = load(h, "development", 2020)
    gp, ids, when, _, _, z, _ = setup(h)
    mask, first, rows, sites, fields, y, *_ = inputs(h.parent, network, gp, False)
    validate(h / "calendar-0494f83/months", mask)
    np.testing.assert_array_equal(ids, sites)
    np.testing.assert_array_equal(when, dense["ending"])
    np.testing.assert_array_equal(dense["ids"], ids)
    np.testing.assert_array_equal(when, np.datetime64("2020-01-01T01") + rows[: len(when)])
    np.testing.assert_array_equal(first[: len(when)], calendar_rows(mask["ending"], when, 2005))
    y = y[: len(when)]
    if fixed:
        years = (mask["ending"] - HOUR).astype("datetime64[Y]").astype(int) + 1970
        keep = standard(mask["active"], years)
        if keep.sum() != 19:
            raise ValueError("unexpected long-reporting subset")
        y = np.where(keep, y, np.nan)
    n = y.shape[1]
    (ebk,) = np.flatnonzero(mask["context"] == "EBK")
    stats = []
    series = []
    ref = dense["original"][..., 0]
    with np.load(trees) as t, np.load(early) as prior, np.load(width) as raw:
        for a in (prior, t, raw):
            np.testing.assert_array_equal(ids, a["ids"])
        np.testing.assert_array_equal(prior["ending"], when)
        np.testing.assert_array_equal(raw["ending_utc"][: len(y)], when)
        # Check the two independently retained full-year controls first.
        for year in [2005, 2020, *[int(k) for k in YEARS if k not in (2005, 2020)]]:
            active = mask["active"][calendar_rows(mask["ending"], when, year)]
            obs = np.where(active, y, np.nan)
            count = np.isfinite(obs).sum(1)
            if count.min() < 10:
                raise ValueError("insufficient reports")
            v = np.array(
                [
                    gp.predict(gp.condition(f[:n], o, "observed"), f[n:])[0]
                    for f, o in zip(fields[: len(y)], obs, strict=True)
                ]
            )
            trial = z.copy()
            trial[..., 0] = v
            speed = np.full_like(v, np.nan)
            for q, (_, hold) in enumerate(blocks(when), 1):
                speed[hold] = evaluate((t[f"q{q}_offset"], t[f"q{q}_trees"]), trial[hold])
            if fixed and year == 2020:
                np.testing.assert_array_equal(obs, y)
                save(
                    Path("fixed.npz"),
                    ids=ids,
                    members=mask["context"][keep],
                    ending=when,
                    speed=speed,
                )
            if not fixed and year in (2005, 2020):
                src = "early" if year == 2005 else "dated"
                np.testing.assert_allclose(v, raw[src][: len(y), 0], rtol=0, atol=1e-8)
                np.testing.assert_array_equal(
                    speed, prior["original"][..., 0] if year == 2005 else ref
                )
            stats.append(
                dict(
                    year=year,
                    minimum=count.min(),
                    mean=count.mean(),
                    maximum=count.max(),
                    ebk=np.isfinite(obs[:, ebk]).sum(),
                    mae_hourly=abs(speed - ref).mean(),
                    mae_means=abs((speed - ref).mean(0)).mean(),
                )
            )
            series.append(
                np.stack([v.mean(0), (0.75 * v + 0.25 * z[..., 1]).mean(0), speed.mean(0)])
            )
            print(year, count.min(), count.max(), stats[-1]["mae_means"], flush=True)
    frame = pd.DataFrame(stats)
    values = np.stack(series)[frame.year.argsort().to_numpy()]
    frame = frame.sort_values("year")
    np.testing.assert_array_equal(frame.year, YEARS)
    outputs = []
    for k, name in enumerate(("gp", "blend", "directional")):
        output = pd.DataFrame(summarize(values[:, k]))
        outputs.append(output.assign(method=name, site=ids))
    save(Path("history.npz"), ids=ids, years=YEARS, ending=when, means=values)
    pd.concat(outputs).to_csv("sites.csv", mode="x", index=False)
    frame.to_csv("years.csv", mode="x", index=False)


if __name__ == "__main__":
    if sys.argv[2:] not in ([], ["fixed"]):
        raise ValueError("unexpected network choice")
    run(Path(sys.argv[1]), fixed=bool(sys.argv[2:]))
