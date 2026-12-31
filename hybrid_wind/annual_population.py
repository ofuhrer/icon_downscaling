"""Separate site mix and reporting hours from changes in annual model comparisons."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .boundary import GRID
from .corridor_events import PREDICTIONS
from .matched_changes import align
from .monthly_estimates import align_points, compare
from .produce import digest
from .score_pair import spatial_difference
from .season_budget import read
from .season_sample import MONTHLY, REPLICATION
from .terrain_support import SAMPLES
from .verification_plan import annual_sets


def reconstruct(obs, control, sampled, ix, weights):
    """Use exact observed-hour denominators and weighted hourly errors, without imputing winds."""
    valid = np.isfinite(obs)
    if (
        obs.ndim != 2
        or obs.shape != control.shape
        or ix.ndim != 1
        or weights.shape != ix.shape
        or not valid.any(0).all()
        or np.isinf(obs).any()
        or not np.isfinite(control[valid]).all()
        or len(ix) == 0
        or ix[0] < 0
        or ix[-1] >= len(obs)
        or np.any(np.diff(ix) <= 0)
        or not np.isfinite(weights).all()
        or (weights <= 0).any()
        or not np.isclose(weights.sum(), len(obs))
        or sampled.shape != obs[ix].shape
        or not np.isfinite(sampled[valid[ix]]).all()
    ):
        raise ValueError("inconsistent observations, controls or dates")
    base = np.where(valid, control.astype(float) - obs, 0)
    target = np.where(valid[ix], sampled.astype(float) - obs[ix], 0)

    def mean(x, y):
        return (x.sum(0) + weights @ (y - x[ix])) / valid.sum(0)

    return mean(abs(base), abs(target)), mean(base, target)


def scores(point, sample, mask, ix, weight, proxy):
    y = np.where(mask, point["obs"], np.nan).astype(float)
    ref = np.where(mask, point["mlwind"] - y, np.nan)
    hourly, bias = reconstruct(y, point[proxy], sample["projected"][..., 0], ix, weight)
    out = {"mlwind": (np.nanmean(abs(ref), 0), np.nanmean(ref, 0)), "projected": (hourly, bias)}
    out["grid_blend"] = reconstruct(y, point[proxy], sample["grid_blend"][..., 0], ix, weight)
    return out


def valley_coverage(year, panel, obs, use, tpi, keep):
    """Count measured exceedances only. The projected model covers sampled dates."""
    if (
        use.shape != obs.shape
        or keep.shape != obs.shape[1:]
        or keep.shape != tpi.shape
        or not np.isfinite(tpi).all()
        or np.any(use & ~np.isfinite(obs))
    ):
        raise ValueError("invalid report selection")
    valley = tpi < -50
    events = valley & (obs > 8)
    return dict(
        year=year,
        panel=panel,
        valley_sites=int((valley & keep).sum()),
        all_events=int(events.sum()),
        at_sites=int((events & keep).sum()),
        eligible=int((events & keep & use).sum()),
    )


def population_change(frame):
    """Attribute the 2023 minus 2019 difference in MAE gaps, in a fixed order."""
    order = ["own", "intersection", "fixed_sites", "paired"]
    rows = []
    for metric in ("hourly", "bias"):
        table = frame.pivot(index=["year", "panel", "site"], columns="method", values=metric)
        if table.isna().any().any():
            raise ValueError("incomplete station scores")
        for control in ("mlwind", "grid_blend"):
            loss = table.projected.abs() - table[control].abs()
            scores = loss.groupby(["year", "panel"]).mean().unstack()[order]
            diff = scores.loc[2023] - scores.loc[2019]
            pieces = diff.iloc[:-1].to_numpy() - diff.iloc[1:].to_numpy()
            row = dict(
                metric=metric,
                control=control,
                total=diff.own,
                annual_selection=pieces[0],
                joint_selection=pieces[1],
                missing_hours=pieces[2],
                matched=diff.paired,
            )
            np.testing.assert_allclose(row["total"], pieces.sum() + diff.paired, rtol=0, atol=1e-12)
            rows.append(row)
    return pd.DataFrame(rows)


def run(h):
    points = [
        read(h / f"corridor-transfer-8893511/predictions-{year}.npz", PREDICTIONS[year])
        for year in (2019, 2023)
    ]
    valid, shared, ix, sizes = align(*points)
    annual = [align_points(p, year) for p, year in zip(points, (2019, 2023), strict=True)]
    intersection = np.logical_and.reduce(
        [annual_sets(p["ending"], np.isfinite(p["obs"]))[1] for p in annual]
    )
    if (shared & ~intersection).any() or not shared.any():
        raise ValueError("inconsistent shared sites")
    grid = h.parent / "sek2020/grid.npz"
    if digest(grid) != GRID:
        raise ValueError("changed station coordinates")
    ids = points[0]["ids"]
    with np.load(grid) as f:
        j = pd.Index(f["sites"]).get_indexer(ids)
        if min(j) < 0:
            raise ValueError("unknown holdout")
        e, n = f["sx"][j], f["sy"][j]
    rows = []
    stations = []
    counts = []
    for original, point, year, days in zip(
        points, annual, (2019, 2023), (MONTHLY, REPLICATION), strict=True
    ):
        folder, sha = SAMPLES[year]
        sample = read(h / folder / "sample.npz", sha)
        _, old = compare(original, sample, days)
        usable = np.isfinite(point["obs"])
        own = annual_sets(point["ending"], usable)[1]
        if (shared & ~own).any() or (valid & ~usable).any():
            raise ValueError("joint panel includes missing reports")
        ends = point["ending"][ix]
        np.testing.assert_array_equal(sample["ending"], ends)
        start = pd.DatetimeIndex(ends - np.timedelta64(1, "h"))
        np.testing.assert_array_equal(start.days_in_month.to_numpy(), np.repeat(sizes, 48))
        weights = start.days_in_month.to_numpy() / 2
        for proxy in ("blend", "directional", "mlwind"):
            for panel, mask, keep in (
                ("own", usable, own),
                ("intersection", usable, intersection),
                ("fixed_sites", usable, shared),
                ("paired", valid, shared),
            ):
                if proxy == "blend":
                    counts.append(
                        valley_coverage(year, panel, point["obs"], mask, point["tpi"], keep)
                    )
                inputs = {k: point[k][:, keep] for k in ("obs", "mlwind", proxy)}
                fields = {k: sample[k][:, keep] for k in ("projected", "grid_blend")}
                estimates = scores(inputs, fields, mask[:, keep], ix, weights, proxy)
                for method, (hourly, bias) in estimates.items():
                    if panel == "own" and proxy == "blend":
                        prior = old[old.method == method]
                        np.testing.assert_array_equal(prior.station, ids[keep])
                        for before, after in [(prior.bias, bias), (prior.hourly_mae, hourly)]:
                            np.testing.assert_allclose(before, after, rtol=0, atol=1e-10)
                    if proxy == "blend":
                        stations.append(
                            pd.DataFrame(
                                dict(
                                    year=year,
                                    panel=panel,
                                    method=method,
                                    site=ids[keep],
                                    n=mask[:, keep].sum(0),
                                    hourly=hourly,
                                    bias=bias,
                                )
                            )
                        )
                for method in ("mlwind", "grid_blend"):
                    for k, metric in enumerate(("hourly", "means")):
                        a, b = [abs(estimates[label][k]) for label in ("projected", method)]
                        if k == 0 and any(
                            (estimates[label][k] < 0).any() for label in ("projected", method)
                        ):
                            raise ValueError("negative estimate of absolute error")
                        stats = spatial_difference(e[keep], n[keep], np.zeros_like(a), a, b)
                        rows.append(
                            dict(
                                year=year,
                                panel=panel,
                                sites=keep.sum(),
                                reports=mask[:, keep].sum(),
                                proxy=proxy,
                                reference=method,
                                metric=metric,
                                hybrid=a.mean(),
                                control=b.mean(),
                                **stats,
                            )
                        )
    pd.DataFrame(counts).to_csv("valleys.csv", index=False, mode="x")
    site_data = pd.concat(stations)
    site_data.to_csv("sites.csv", mode="x", index=False)
    population_change(site_data).to_csv("composition.csv", mode="x", index=False)
    table = pd.DataFrame(rows)
    table.to_csv("contrasts.csv", mode="x", index=False)
    print(table[table.proxy == "blend"].round(4).to_string(index=False))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
