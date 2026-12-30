"""Build an outcome-blind time mask and a simultaneous 10 km conditioning exclusion."""

from pathlib import Path
import sys

import numpy as np
from scipy.spatial.distance import cdist

from .replay import save


def split_masks(hours, excluded):
    """Exact training/validation overlap and a stricter one-hour predictor margin."""
    strict = ~np.isin(hours, excluded)
    buffer = strict & ~np.isin(hours - 1, excluded) & ~np.isin(hours + 1, excluded)
    return strict, buffer


def design(inventory, metadata, source):
    import pandas as pd

    a = np.load(inventory)
    baseline = np.load(source / "annual-context.npz")
    obs = np.load(source / "annual-target.npz")
    swiss = (obs["smn"] | obs["spn"]).astype(bool)
    sites = obs["ids"][swiss]
    contexts = baseline["context"]
    n = len(contexts)
    np.testing.assert_array_equal(np.r_[contexts, sites], a["ids"])
    if set(contexts) & set(obs["ids"]) or n != 685 or len(sites) != 48:
        raise ValueError("wrong site partition")
    np.testing.assert_array_equal(
        a["finite"][(a["times"] > 0) & (a["times"] <= 8784), :n], np.isfinite(baseline["y"])
    )
    stations = pd.read_csv(metadata).set_index("station").loc[a["ids"]]
    xy = stations[["x", "y"]].to_numpy()
    if not np.isfinite(xy).all() or not stations.index.is_unique:
        raise ValueError("ambiguous coordinates")
    g = np.load(source / "grid.npz")
    np.testing.assert_array_equal(g["sites"], obs["ids"])
    if np.hypot(xy[n:, 0] - g["sx"][swiss], xy[n:, 1] - g["sy"][swiss]).max() > 3:
        raise ValueError("inconsistent verification coordinates")
    dist = cdist(xy[n:], xy[:n])
    keep = dist.min(axis=0) >= 10000
    print(
        "eligible",
        keep.sum(),
        "nearest context metres",
        np.percentile(dist.min(1), [0, 50, 100]),
        "sites <1 / <5 / <10 km",
        [(dist.min(1) < r).sum() for r in (1000, 5000, 10000)],
    )
    excluded = np.unique(np.r_[a["train"], a["val_target"], a["val_context"]])
    for year in (2019, 2020, 2023):
        epoch = np.datetime64("2020-01-01T00")
        start, stop = (
            int((np.datetime64(f"{yr}-01-01T00") - epoch) / np.timedelta64(1, "h"))
            for yr in [year, year + 1]
        )
        times = np.arange(start + 1, stop + 1)
        rows = np.searchsorted(a["times"], times)
        np.testing.assert_array_equal(a["times"][rows], times)
        if not np.isin(times, a["grid_time"]).all():
            raise ValueError("missing grid hours")
        exact, mask = split_masks(times, excluded)
        finite = a["finite"][rows]
        count = finite[:, :n][:, keep].sum(1)
        print(
            year,
            "hours",
            len(times),
            "overlap",
            epoch + times[~exact],
            "with margin",
            epoch + times[~mask],
            "retained",
            mask.sum(),
            "available site hours",
            int(finite[mask, n:].sum()),
            "buffered context min/mean",
            count.min(),
            round(count.mean(), 2),
        )
        save(
            Path(f"split-{year}.npz"),
            hour=times,
            nonoverlap=exact,
            with_margin=mask,
            available=finite[:, n:],
            ids=sites,
            context=contexts[keep],
            excluded=contexts[~keep],
            nearest_m=dist[:, keep].min(1),
            count=count,
        )


def prepare(source, plan, dest, pilot):
    with np.load(source / "annual-context.npz") as a, np.load(plan) as split:
        np.testing.assert_array_equal(a["t"], split["hour"])
        n = len(a["context"])
        ids = a["ids"]
        idx = np.flatnonzero(np.isin(a["context"], split["context"]))
        np.testing.assert_array_equal(a["context"][idx], split["context"])
        if set(ids) & set(split["context"]) or split["nearest_m"].min() < 10000:
            raise ValueError("conditioning exclusion failed")
        limit = 24 if pilot else len(a["t"])
        fields = dict(ids=ids, context=split["context"], t=a["t"][:limit], y=a["y"][:limit, idx])
        np.testing.assert_array_equal(np.isfinite(fields["y"]).sum(1), split["count"][:limit])
        for k in a.files:
            if k not in fields:
                v = a[k][:limit]
                fields[k] = v if v.shape[1] == 1 else v[:, np.r_[idx, n : n + len(ids)]]
        dest.mkdir()
        save(dest / "sparse-context.npz", **fields)


if __name__ == "__main__":
    if sys.argv[1] == "design":
        design(*(Path(p) for p in sys.argv[2:]))
    elif sys.argv[1] in ("pilot", "full"):
        prepare(*(Path(p) for p in sys.argv[2:]), pilot=sys.argv[1] == "pilot")
    else:
        raise ValueError("design, pilot or full")
