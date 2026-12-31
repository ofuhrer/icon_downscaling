"""Can a network response estimated with 2020 weather predict shifts under other weather?"""

from pathlib import Path
import sys
import numpy as np
import pandas as pd

from .annual import paired_changes
from .corridor_events import PREDICTIONS
from .corridor_exposure_score import load, calendar, groups
from .corridor_grid import TREES
from .corridor_score import setup, transfer
from .corridor_trees import evaluate
from .daily import sealed
from .dense_score import speed_metrics
from .flow_inputs import POINTS
from .produce import digest
from .replay import save

PAIRS = "79fe8fff438b791dad0702a4bc6770197b4be8c0319b83951c390a96d85319ce"
FIXED = "3750a64636802dbbf02524b5e339bfbfed9e7ce947f041a000855bf6c1bd2024"
CASES = ("early", "fixed", "without")


def ratios(ref, sparse):
    """All common model hours, independent of verification reports."""
    if (
        ref.ndim != 2
        or ref.shape != sparse.shape
        or not np.isfinite(ref + sparse).all()
        or np.any(ref < 0)
        or np.any(sparse < 0)
        or np.any(sparse.mean(0) <= 0)
    ):
        raise ValueError("incomplete or invalid network pair")
    return ref.mean(0) / sparse.mean(0)


def assess(d, year, preds):
    ids, obs, t = d["ids"], d["obs"], d["ending"]
    balanced, full = calendar(year, t, obs)
    masks = groups(d, balanced)
    masks.update({site: ids == site for site in ids})
    stats = []
    pairs = []
    ref = preds["dated"]
    for key, v in preds.items():
        if not np.isfinite(v).all() or v.shape != obs.shape or (v < 0).any():
            raise ValueError("incomplete speed")
        diff = (v - ref).mean(0)
        for group, m in masks.items():
            if not m.any():
                continue
            a = diff[m]
            stats.append(
                dict(
                    method=key,
                    year=year,
                    group=group,
                    sites=m.sum(),
                    wind=v[:, m].mean(),
                    delta=a.mean(),
                    absolute=abs(a).mean(),
                    largest=abs(a).max(),
                    over01=(abs(a) > 0.1).sum(),
                    **speed_metrics(obs[:, m], v[:, m]),
                )
            )
        if key != "dated":
            result = paired_changes(full(obs), full(v), full(ref), d["e"], d["n"], seed=year)
            pairs.append(result.assign(method=key, year=year))
    return pd.DataFrame(stats), pd.concat(pairs)


def run(h):
    gp, ids, when, _, _, _, geo = setup(h)
    control = h / "report-sensitivity-3346016/year.npz"
    fixed = h / "fixed-mask-19c7735/fixed.npz"
    model = h / "corridor-trees-304f6f7/trees.npz"
    if list(map(digest, (control, fixed, model))) != [PAIRS, FIXED, TREES]:
        raise ValueError("changed weather controls")
    with np.load(control) as c, np.load(fixed) as f, np.load(model) as g:
        for src in (c, f, g):
            np.testing.assert_array_equal(src["ids"], ids)
        for src in (c, f):
            np.testing.assert_array_equal(src["ending"], when)
        trees = g["table_offset"], g["table_trees"]
        members = f["members"]
        baseline = load(h, "development", 2020)
        np.testing.assert_array_equal(c["dense"], baseline["original"][..., 0])
        base = dict(dated=c["dense"], early=c["early"], without=c["without"], fixed=f["speed"])
    scales = {k: ratios(base["dated"], base[k]) for k in CASES}
    tables = [assess(baseline, 2020, base)]
    save(Path("ratios.npz"), ids=ids, members=members, **scales)
    for year, (_, sha) in POINTS.items():
        annual = sealed(h / "net-transfer-6036343", str(year))
        reference = h / f"corridor-transfer-8893511/predictions-{year}.npz"
        if digest(reference) != PREDICTIONS[year]:
            raise ValueError("wrong validation weather")
        data = load(h, "transfer", year)
        times, z, _ = transfer(h, year, ids, geo, gp)
        forecasts = {}
        with np.load(annual) as a, np.load(reference) as r:
            if str(a["reference"]) != sha:
                raise ValueError("changed inputs")
            for src in (a, r, data):
                np.testing.assert_array_equal(src["ids"], ids)
                np.testing.assert_array_equal(src["ending"], times)
            np.testing.assert_array_equal(a["members"], members)
            np.testing.assert_array_equal(data["obs"], r["obs"])
            np.testing.assert_allclose(a["dated"], r["gp"], atol=1e-8, rtol=0)
            for k in ("dated", *CASES):
                z[..., 0] = a[k]
                forecasts[k] = evaluate(trees, z)
                if k == "dated":
                    np.testing.assert_array_equal(forecasts[k], r["directional"])
                    np.testing.assert_array_equal(forecasts[k], data["original"][..., 0])
                else:
                    forecasts[k + "_scaled"] = forecasts[k] * scales[k]
            for k in ("mlwind", "blend", "rea"):
                forecasts[k] = r[k]
        save(Path(str(year) + ".npz"), ids=ids, ending=times, **forecasts)
        tables.append(assess(data, year, forecasts))
        print(year, digest(annual), len(times), flush=True)
    for cols, name in zip(zip(*tables, strict=True), ["scores", "changes"], strict=True):
        pd.concat(cols).to_csv(name + ".csv", mode="x", index=False)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
