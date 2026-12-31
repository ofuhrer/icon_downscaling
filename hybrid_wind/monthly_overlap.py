"""Compare two national solves only for dates common to both 2019 selections."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_check import assess
from .corridor_events import PREDICTIONS
from .corridor_transfer_score import PAIRS
from .interval_transfer import evaluate
from .season_budget import read
from .season_sample import MONTHLY, EXTENSION, CONTINUOUS
from .season_score import read as load_day, losses, pair_scores, stack


def match(ends, days, *, continuous=False):
    if continuous:
        if tuple(days) not in CONTINUOUS.values():
            raise ValueError("unexpected continuous interval")
    elif not set(days) <= MONTHLY or len(days) != len(set(days)):
        raise ValueError("invalid selection")
    starts = (ends - np.timedelta64(1, "h")).astype("datetime64[D]")
    mask = np.isin(starts, np.array(sorted(days), dtype="datetime64[D]"))
    dates = np.unique(starts[mask])
    if continuous and tuple(map(str, dates)) != tuple(days):
        raise ValueError("missing comparison days")
    if not len(dates):
        raise ValueError("no common dates")
    expected = (dates[:, None] + np.arange(1, 25).astype("timedelta64[h]")).ravel()
    np.testing.assert_array_equal(ends[mask], expected)
    return list(map(str, dates)), mask


def run(root, mode):
    old = read(root / "series-6035650-4fca3cc/paired.npz", PAIRS)
    point = read(root / "corridor-transfer-8893511/predictions-2019.npz", PREDICTIONS[2019])
    requested = {"first": EXTENSION[0] + EXTENSION[1], "full": MONTHLY, **CONTINUOUS}[mode]
    days, mask = match(old["ending_utc"], requested, continuous=mode in CONTINUOUS)
    folder = root / "season-results"
    if mode in CONTINUOUS:
        from .season_chain import verify

        folder = root / "opening-results"
        verify(folder, days)
    batch = [load_day(root, folder, day, point) for day in days]
    for d, *_ in batch:
        for k in ("ids", "tpi", "e", "n"):
            np.testing.assert_array_equal(old[k], d[k])
    for k in ("obs", "measured", "mlwind", "ending_utc", "point_blend"):
        np.testing.assert_array_equal(old[k][mask], np.concatenate([b[0][k] for b in batch]))
    fields = stack(batch, 2)
    for i, k in enumerate(("rea", "rea_u", "rea_v")):
        np.testing.assert_array_equal(old[k][mask], fields["rea"][..., i])
    np.testing.assert_allclose(old["blend"][mask], fields["grid_blend"][..., 0], atol=2e-6, rtol=0)
    wind = dict(
        projected=fields["projected"],
        original=np.stack([old[k][mask] for k in ("hybrid", "hybrid_u", "hybrid_v")], -1),
    )
    bounds = dict(
        projected=tuple(np.concatenate([b[i] for b in batch]) for i in (3, 4)),
        original=tuple(old[k][mask] for k in ("lower", "upper")),
    )
    y, m = old["obs"][mask], old["measured"][mask]
    rows, pairs, limits = [], [], []
    for label, idx in [("combined", slice(None))] + [
        (day, slice(i * 24, (i + 1) * 24)) for i, day in enumerate(days)
    ]:
        vectors = {k: v[idx] for k, v in wind.items()}
        speed = {k: v[..., 0] for k, v in vectors.items()}
        speed.update({k: old[k][mask][idx] for k in ("mlwind", "blend", "point_blend")})
        rows.extend(assess(label, "projected", y[idx], m[idx], old["tpi"], {**speed, **vectors}))
        pairs.extend(pair_scores(label, old, losses(y[idx], m[idx], speed, vectors)))
        for name, (lo, hi) in bounds.items():
            for selection, valid in (("all", np.isfinite(y[idx])), ("strong", y[idx] > 8)):
                if valid.any():
                    limits.append(
                        dict(
                            day=label,
                            method=name,
                            selection=selection,
                            **evaluate(y[idx][valid], lo[idx][valid], hi[idx][valid]),
                        )
                    )
    for key, values in (("scores", rows), ("pairs", pairs), ("limits", limits)):
        pd.DataFrame(values).to_csv(key + ".csv", mode="x", index=False)
    print(days)
    print(
        pd.DataFrame(rows).query("day=='combined' and group=='all'").round(4).to_string(index=False)
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
