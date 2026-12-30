"""2020 point experiment using the same weather under dense and sparse conditioning."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .annual import paired_changes
from .holdout import MODEL
from .interval_transfer import evaluate
from .network_replay import matching_hours
from .portable import Frozen
from .produce import digest
from .replay import save
from .variance import intervals

PLAN = "08f2babc406d06932fa7543b1e4ba8e42b464859295bad54b130c0bf2f1382f2"
REFERENCE = "c77cfd0153592cf5502b0142d1a3c50bcf9e6b98e71f1b75c4a91a2169e357e0"


def terrain(tpi):
    if not np.isfinite(tpi).all():
        raise ValueError("missing terrain")
    return (tpi > 50).astype(int) + 2 * (tpi < -50).astype(int)


def factors(scores, groups):
    """Pool 20 pseudo-reports with each local class, retaining the original rank rule."""
    if (
        scores.ndim != 1
        or scores.shape != groups.shape
        or len(scores) < 10
        or not np.isfinite(scores).all()
        or scores.min() < 0
        or not np.isin(groups, [0, 1, 2]).all()
    ):
        raise ValueError("invalid leave-one-out sample")
    order = scores.argsort()
    values = scores[order]
    pool = np.quantile(values, 0.9, method="higher")
    out = [pool]
    for group in [0, 1, 2]:
        sel = groups[order] == group
        # Interpolate the two empirical CDFs. Both use rank/(n-1) so the
        # left inverse of the pooled CDF is the higher 90th percentile.
        n = sel.sum()
        if n < 2:
            out.append(pool)
            continue
        base = np.arange(len(scores)) / (len(scores) - 1)
        local = np.maximum(sel.cumsum() - 1, 0) / (n - 1)
        cdf = (20 * base + n * local) / (20 + n)
        out.append(values[np.searchsorted(cdf, 0.90)])
    return np.asarray(out)


def scales(gp, x, y, tpi):
    speed, mu, sd = gp.leave_one_out(x, y)
    lo, hi = intervals(gp, mu, sd)
    good = np.isfinite(y)
    return factors(abs(y[good] - speed) / (0.5 * (hi - lo)), terrain(tpi[good]))


def replay(root, pilot):
    src = root / "sek2020"
    h = root / "hybrid"
    net = h / "network20-ba07284"
    model = h / "portable-be2fa5e/frozen.npz"
    plan = h / "quality-747e56d/plan-2020.npz"
    ref = h / "netcompare-36b1356/comparison.npz"
    if (digest(model), digest(plan), digest(ref)) != (MODEL, PLAN, REFERENCE):
        raise ValueError("unexpected controls")
    gp = Frozen(model)
    with (
        np.load(src / "annual-context.npz") as a,
        np.load(src / "annual-target.npz") as b,
        np.load(net / "archive-mask.npz") as m,
        np.load(net / "context-2020.npz") as now,
        np.load(plan) as p,
        np.load(ref) as z,
    ):
        first, later = matching_hours(m["ending"])
        rows = z["hours"] - 1
        np.testing.assert_array_equal(now["ending"][rows], m["ending"][later])
        np.testing.assert_array_equal(p["ending_utc"], now["ending"])
        np.testing.assert_array_equal(p["ids"], z["ids"])
        np.testing.assert_array_equal(a["ids"], b["ids"])
        for v in (m, now):
            np.testing.assert_array_equal(v["context"], p["context"])
        for v in (a, b):
            np.testing.assert_array_equal(v["t"], np.arange(1, 8785))
        j = np.flatnonzero(np.isin(b["ids"], z["ids"]))
        np.testing.assert_array_equal(b["ids"][j], z["ids"])
        if set(p["context"]) & set(a["ids"]) or len(set(p["context"])) != 121:
            raise ValueError("invalid split")
        ix = np.arange(len(rows))
        start = (now["ending"][rows] - np.timedelta64(1, "h")).astype("datetime64[D]")
        check = np.flatnonzero(
            np.isin(start, np.array(["2020-02-11", "2020-07-15"], dtype="datetime64[D]"))
        )
        if len(check) != 48:
            raise ValueError("missing two development days")
        if pilot:
            ix = check
        target = rows[ix]
        y = now["y"][target]
        sparse = np.where(m["active"][first[ix]], y, np.nan)
        obs = np.where(p["good"][target], b["obs"][np.ix_(target, j)], np.nan)
        raw = b["rea"][np.ix_(target, j)].astype(float)
        ctx = np.array([list(a["context"]).index(k) for k in p["context"]])
        n = len(ctx)
        np.testing.assert_array_equal(
            y[np.isfinite(y)], a["y"][np.ix_(target, ctx)][np.isfinite(y)]
        )
        cols = np.r_[ctx, len(a["context"]) + j]
        features = np.empty((len(target), len(cols), len(gp.names)), dtype="f4")
        for i, key in enumerate(gp.names):
            features[:, :, i] = np.broadcast_to(a[key], (8784, len(a["context"]) + len(a["ids"])))[
                np.ix_(target, cols)
            ]
        tpi = features[0, :, gp.names.index("TOPO_TPI_2000M")]
        data = dict(
            ids=z["ids"],
            ending_utc=now["ending"][target],
            obs=obs,
            raw=raw,
            tpi=tpi[n:],
            e=features[0, n:, gp.names.index("TOPO_EASTING")],
            n=features[0, n:, gp.names.index("TOPO_NORTHING")],
            plan=PLAN,
            model=MODEL,
            reference=REFERENCE,
        )
        for key, reports in (("dated", y), ("early", sparse)):
            counts = np.isfinite(reports).sum(1)
            if counts.min() < 10:
                raise ValueError("too few reports")
            values = z[key][ix]
            # Reconstruct point controls on both development days and on
            # the first hour of each month in the full-year experiment.
            sample = np.flatnonzero(
                np.isin(ix, check)
                | (np.diff(start[ix].astype("datetime64[M]").astype(int), prepend=-1) != 0)
            )
            for k in sample:
                x = features[k]
                out = gp.predict(gp.condition(x[:n], reports[k], "observed"), x[n:])
                np.testing.assert_allclose(out, values[k], atol=1.0e-5, rtol=0)
            mult = np.stack(
                [scales(gp, x[:n], v, tpi[:n]) for x, v in zip(features, reports, strict=True)]
            )
            data[key + "_scale"] = mult
            data[key + "_count"] = counts
            data[key] = values
            print(
                key,
                "replayed",
                len(sample),
                "hours, reports",
                counts.min(),
                counts.max(),
                "factor p05,50,95",
                np.quantile(mult[:, 0], [0.05, 0.5, 0.95]),
                flush=True,
            )
        if not pilot:
            if len(target) != 8760 or np.isfinite(obs).sum() != p["good"][rows].sum():
                raise ValueError("wrong year")
            with np.load("pilot.npz") as control:
                for key, item in data.items():
                    expected = item[check] if np.ndim(item) and len(item) == len(target) else item
                    np.testing.assert_array_equal(expected, control[key])
            print("both days matched pilot", flush=True)
        save(Path("pilot.npz" if pilot else "year.npz"), **data)
    return gp, data


def score(gp, d, pilot):
    obs = d["obs"]
    group = terrain(d["tpi"])
    tables = []
    changes = []
    for key in ("dated", "early"):
        speed, mu, sd = np.moveaxis(d[key], 1, 0)
        lo, hi = intervals(gp, mu, sd)
        half = (hi - lo) / 2
        f = d[key + "_scale"]
        for centre, mid in (("gp", speed), ("blend", 0.75 * speed + 0.25 * d["raw"])):
            losses = {}
            for name, scale in (
                ("translated", None),
                ("symmetric", 1.0),
                ("pooled", f[:, :1]),
                ("terrain", f[:, group + 1]),
            ):
                low, high = (
                    (lo + (mid - speed), hi + (mid - speed))
                    if scale is None
                    else (mid - half * scale, mid + half * scale)
                )
                low = low.clip(min=0)
                losses[name] = (
                    high - low + 20 * (np.maximum(low - obs, 0) + np.maximum(obs - high, 0))
                )
                for label, subset in (
                    ("all", True),
                    ("high", group == 1),
                    ("valley", group == 2),
                    ("above8", obs > 8),
                ):
                    use = np.isfinite(obs) & subset
                    tables.append(
                        dict(
                            network=key,
                            centre=centre,
                            method=name,
                            group=label,
                            **evaluate(obs[use], low[use], high[use]),
                        )
                    )
            if not pilot:
                # Keep 29 February empty to preserve the time blocks.
                def calendar(v):
                    out = np.full((8784, len(group)), np.nan)
                    rows = (d["ending_utc"] - np.datetime64("2020-01-01T01")) // np.timedelta64(
                        1, "h"
                    )
                    out[rows] = v
                    return out

                for method, reference in [
                    ("pooled", "symmetric"),
                    ("terrain", "pooled"),
                    ("terrain", "translated"),
                ]:
                    a = calendar(losses[method])
                    b = calendar(losses[reference])
                    delta = paired_changes(
                        np.where(np.isfinite(a), 0.0, np.nan), a, b, d["e"], d["n"], seed=2020
                    )
                    changes.append(
                        delta.iloc[[0]].assign(
                            metric="interval_score",
                            network=key,
                            centre=centre,
                            method=method,
                            reference=reference,
                        )
                    )
    frame = pd.DataFrame(tables)
    frame.to_csv("pilot_scores.csv" if pilot else "scores.csv", index=False, mode="x")
    print(
        frame[(frame.centre == "blend") & (frame.group.isin(["all", "high"]))]
        .round(4)
        .to_string(index=False)
    )
    if changes:
        pd.concat(changes).to_csv("changes.csv", index=False, mode="x")


if __name__ == "__main__":
    source, mode = sys.argv[1:]
    if mode not in ("pilot", "year"):
        raise ValueError("choose pilot or year")
    small = mode == "pilot"
    score(*replay(Path(source), small), small)
