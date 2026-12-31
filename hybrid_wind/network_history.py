"""How much can the changing reporting network move site means under fixed weather?"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .holdout import MODEL
from .network_replay import inputs
from .portable import Frozen
from .produce import digest
from .replay import save

YEARS = np.arange(2005, 2025)


def align(ending):
    """Map each year's non-leap UTC interval starts onto the same 365 days."""
    expected = np.arange("2005-01-01T01", "2025-01-01T01", dtype="datetime64[h]")
    np.testing.assert_array_equal(ending, expected)
    starts = expected - np.timedelta64(1, "h")
    years = starts.astype("datetime64[Y]").astype(int) + 1970
    month = starts.astype("datetime64[M]")
    day = starts.astype("datetime64[D]") - month.astype("datetime64[D]")
    leap = (month.astype(int) % 12 == 1) & (day == np.timedelta64(28, "D"))
    rows = np.flatnonzero(~leap).reshape(len(YEARS), 8760)
    for values in (month.astype(int) % 12, day, starts.astype(int) % 24):
        np.testing.assert_array_equal(values[rows], np.broadcast_to(values[rows[0]], rows.shape))
    np.testing.assert_array_equal(years[rows], np.broadcast_to(YEARS[:, None], rows.shape))
    return rows


def evaluate(root, pilot):
    h = root / "hybrid"
    network = h / "network20-ba07284"
    model = h / "portable-be2fa5e/frozen.npz"
    control = h / "netcompare-36b1356/comparison.npz"
    for path, sha in (
        (model, MODEL),
        (control, "c77cfd0153592cf5502b0142d1a3c50bcf9e6b98e71f1b75c4a91a2169e357e0"),
        (
            network / "archive-mask.npz",
            "86c051bab3925201031bd316da67f0791029ac9dcdb789d5f97508cc11685bae",
        ),
        (
            network / "context-2020.npz",
            "18cdf25ef6a2174224bc53582048c76f20e9c31cf882f86315693fc265c53504",
        ),
    ):
        if digest(path) != sha:
            raise ValueError(f"changed network input {path.name}")
    gp = Frozen(model)
    mask, first, p, ids, features, y, _, _, _, tpi = inputs(root, network, gp, pilot)
    rows = align(mask["ending"])[:, : len(p)]
    np.testing.assert_array_equal(first, rows[0])
    active = mask["active"]
    np.testing.assert_array_equal(active[rows[15]], np.isfinite(y))
    reports, days = [], []
    with np.load(control) as ref:
        np.testing.assert_array_equal(ids, ref["ids"])
        np.testing.assert_array_equal(p + 1, ref["hours"][: len(p)])
        for year, ix in zip(YEARS, rows, strict=True):
            condition = np.where(active[ix], y, np.nan)
            count = np.isfinite(condition).sum(axis=1)
            if not count.min():
                raise ValueError("missing network")
            reports.append(count)
            values = estimate(gp, features, condition)
            if year in (2005, 2020):
                key = "early" if year == 2005 else "dated"
                np.testing.assert_array_equal(values, ref[key][: len(p)])
            days.append(values[:, 0].reshape(-1, 24, len(ids)).mean(axis=1))
            print(year, count.min(), count.mean(), days[-1].mean(), flush=True)
    data = dict(ids=ids, years=YEARS, tpi=tpi, counts=np.stack(reports), daily=np.stack(days))
    if pilot:
        save(Path("pilot.npz"), **data)
    else:
        with np.load("pilot.npz") as prior:
            for k, v in data.items():
                np.testing.assert_array_equal(
                    prior[k], v[:, : prior[k].shape[1]] if v.ndim > 1 else v
                )
        save(Path("history.npz"), **data)
        summarize(data)


def estimate(gp, features, observations):
    """Use only the 2020 reports that also have support in the mask year."""
    n = observations.shape[1]
    return np.stack(
        [
            gp.predict(gp.condition(x[:n], y, "observed"), x[n:])
            for x, y in zip(features, observations, strict=True)
        ]
    )


def summarize(data):
    speeds = data["daily"].mean(axis=1)
    diff = speeds - speeds[0]
    yearly = pd.DataFrame(
        dict(
            mask_year=YEARS,
            min_reports=data["counts"].min(axis=1),
            mean_reports=data["counts"].mean(axis=1),
            mean_shift=diff.mean(axis=1),
            mean_abs_shift=abs(diff).mean(axis=1),
            minimum=diff.min(axis=1),
            maximum=diff.max(axis=1),
        )
    )
    yearly.to_csv("network_years.csv", mode="x", index=False)
    delta = diff[-1]
    # Resample common weather weeks across both masks. Do not resample sites.
    from .network_error import weights

    w = weights()
    w = np.delete(w, 59, axis=1)
    draws = w @ (data["daily"][-1] - data["daily"][0]) / w.sum(axis=1, keepdims=True)
    np.testing.assert_allclose(draws[0], delta, rtol=0, atol=1e-12)
    low, high = np.quantile(draws[1:], [0.025, 0.975], axis=0)
    sites = pd.DataFrame(
        dict(
            site=data["ids"],
            tpi=data["tpi"],
            shift=delta,
            low=low,
            high=high,
            largest_span=np.ptp(speeds, axis=0),
            blend_shift=0.75 * delta,
        )
    )
    sites.to_csv("network_sites.csv", mode="x", index=False)
    print(yearly.iloc[[0, 5, 10, 15, 19]].round(5).to_string(index=False))
    print(
        "absolute shift >0.1, span >0.1", (abs(delta) > 0.1).sum(), (sites.largest_span > 0.1).sum()
    )
    print("absolute site shift", np.quantile(abs(draws[1:]).mean(axis=1), [0.025, 0.975]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("mode", choices=("pilot", "year"))
    args = parser.parse_args()
    evaluate(args.root, args.mode == "pilot")
