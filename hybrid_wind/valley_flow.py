"""Compare bounded ways of preserving strong REA-L surface winds at valley points."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .corridor_score import FLOW
from .dense_score import speed_metrics
from .daily import sealed
from .produce import digest
from .season_budget import read
from .valley_exposure import ARCHIVE


def winds(h, year, p):
    keys = ("U_10M_AV", "V_10M_AV", "U_ml71", "V_ml71")
    if year == 2020:
        path = h.parent / "sek2020/annual-context.npz"
        if digest(path) != ARCHIVE["annual-context"]:
            raise ValueError("changed development weather")
        with np.load(path) as a:
            t = np.datetime64("2020-01-01T00") + a["t"].astype("timedelta64[h]")
            rows = np.searchsorted(t, p["ending"])
            np.testing.assert_array_equal(t[rows], p["ending"])
            ids = np.r_[a["context"], a["ids"]]
            ix = np.flatnonzero(np.isin(ids, p["ids"]))
            np.testing.assert_array_equal(ids[ix], p["ids"])
            values = [a["NWP_" + k][np.ix_(rows, ix)] for k in keys]
    else:
        d = read(sealed(h / "flow-6035850", f"flow{year}"), FLOW[year])
        for k in ("ending", "ids"):
            np.testing.assert_array_equal(d[k], p[k])
        values = [d[k] for k in keys]
    np.testing.assert_allclose(np.hypot(*values[:2]), p["rea"], atol=2e-6, rtol=1e-6)
    return [a.astype(float) for a in values]


def alternatives(center, raw, tpi, u, v, a, b):
    if (
        center.ndim != 2
        or tpi.shape != center.shape[1:]
        or any(x.shape != center.shape for x in (raw, u, v, a, b))
        or not np.isfinite(center + raw + tpi + u + v + a + b).all()
        or np.any(np.minimum(raw, center) < 0)
    ):
        raise ValueError("misaligned or missing inputs")
    upper = np.hypot(a, b)
    dot = (u * a + v * b) / (np.maximum(1, np.hypot(u, v)) * np.maximum(1, upper))
    ramp = np.clip((raw - 4) / 4, 0, 1) * np.clip(-tpi / 50, 0, 1)
    extra = ramp * np.maximum(0, raw - center)
    # Full retention at equal or stronger surface speed with parallel flow.
    cut = np.sqrt(0.5)
    weight = np.clip((dot - cut) / (1 - cut), 0, 1) * np.clip(
        2 * raw / np.maximum(1, upper) - 1, 0, 1
    )
    return (
        dict(
            original=center,
            coherent=center + weight * extra,
            remainder=center + (1 - weight) * extra,
            unrestricted=center + extra,
        ),
        upper,
        dot,
    )


def run(h, year):
    label = "development" if year == 2020 else "transfer"
    p = read(h / f"corridor-{label}-8893511/predictions-{year}.npz", PREDICTIONS[year])
    y, raw, base, tpi, ids = [p[k] for k in ("obs", "rea", "directional", "tpi", "ids")]
    trials, upper, dot = alternatives(base, raw, tpi, *winds(h, year, p))
    if year == 2020:
        trials["hicar"] = p["hicar"]
    valley = tpi < -50
    pair = np.isin(ids, ["VSMAD", "SLFFLU"])
    groups = dict(
        all=np.ones_like(valley),
        valley=valley,
        other=valley & ~pair,
        outside=~valley,
        **{k: ids == k for k in ids[valley]},
    )
    rows, strata = [], []
    for group, sites in groups.items():
        for method, pred in trials.items():
            rows.append(
                dict(group=group, method=method, **speed_metrics(y[:, sites], pred[:, sites]))
            )
        # Only hours when substituting the fast parent could add a new crossing.
        candidate = np.isfinite(y) & sites & (base <= 8) & (raw > 8)
        for fast in [True, False]:
            for parallel in [True, False]:
                select = candidate & ((raw >= upper) == fast) & ((dot >= np.sqrt(0.5)) == parallel)
                strata.append(
                    dict(
                        group=group,
                        fast=fast,
                        parallel=parallel,
                        hits=(select & (y > 8)).sum(),
                        false=(select & (y <= 8)).sum(),
                    )
                )
    table = pd.DataFrame(rows)
    table.to_csv(f"scores-{year}.csv", mode="x", index=False)
    pd.DataFrame(strata).to_csv(f"regimes-{year}.csv", mode="x", index=False)
    print(table[table.group.isin(["all", "valley", "other"])].round(4).to_string(index=False))


if __name__ == "__main__":
    run(Path(sys.argv[1]), int(sys.argv[2]))
