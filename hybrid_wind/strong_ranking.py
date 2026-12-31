"""Separate annual event frequency errors from errors in ranking windy hours."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional_contrasts import TRIALS
from .conditional_grid import TRANSFER
from .conditional_score import validate_training
from .conditional_sparse import CONTROL
from .conditional_transfer import CASES
from .daily import sealed
from .exceedance import point_fields
from .produce import digest
from .reference_scores import checked


def select_hours(score, count):
    """Largest scores per column. Only break ties by calendar order."""
    if (
        score.ndim != 2
        or count.shape != (score.shape[1],)
        or not np.isfinite(score).all()
        or not np.issubdtype(count.dtype, np.integer)
        or (count < 0).any()
        or (count > len(score)).any()
    ):
        raise ValueError("invalid scores or budgets")
    order = np.argsort(-score, axis=0, kind="stable")
    out = np.zeros(score.shape, bool)
    np.put_along_axis(out, order, np.arange(len(score))[:, None] < count, axis=0)
    np.testing.assert_array_equal(out.sum(0), count)
    return out


def forecasts(mean, prob):
    if (
        mean.shape != prob.shape
        or not np.isfinite(mean + prob).all()
        or (mean < 0).any()
        or (prob < 0).any()
        or (prob > 1).any()
    ):
        raise ValueError("invalid forecasts")
    count = np.rint(prob.sum(0)).astype(int)
    return {
        "above8": mean > 8,
        "rank_speed": select_hours(mean, count),
        "rank_probability": select_hours(prob, count),
    }


def diagnostics(obs, mean, prob, raw, tpi, ids):
    methods = forecasts(mean, prob)
    if raw.shape != obs.shape or obs.shape != mean.shape or not np.isfinite(raw).all():
        raise ValueError("unmatched data")
    valid = np.isfinite(obs)
    event = obs > 8
    # Diagnostic only. Supply the actual count and reporting mask to every ranking.
    for name, score in [("speed", mean), ("probability", prob), ("rea", raw)]:
        methods["known_count_" + name] = select_hours(np.where(valid, score, -1.0), event.sum(0))
    records = []
    for name, flag in methods.items():
        hits = (flag & event).sum(0)
        false = (flag & valid & ~event).sum(0)
        records.append(
            pd.DataFrame(
                dict(
                    method=name,
                    site=ids,
                    tpi=tpi,
                    n=valid.sum(0),
                    events=event.sum(0),
                    hits=hits,
                    false=false,
                    miss=event.sum(0) - hits,
                    expected=np.where(valid, prob, 0).sum(0),
                )
            )
        )
    sites = pd.concat(records, ignore_index=True)
    rows = []
    for label, s in [
        ("all", sites),
        ("high", sites[sites.tpi > 50]),
        ("valley", sites[sites.tpi < -50]),
    ]:
        for method, g in s.groupby("method", sort=False):
            total = g[["n", "events", "hits", "false", "miss"]].sum().to_dict()
            hit, fp, n = total["hits"], total["false"], total["events"]
            rows.append(
                dict(
                    group=label,
                    method=method,
                    sites=len(g),
                    **total,
                    recall=hit / n if n else np.nan,
                    csi=hit / (n + fp) if n + fp else np.nan,
                    site_count_mae=abs(g.hits + g.false - g.events).mean(),
                    concentration=g.events.nlargest(2).sum() / n if n else np.nan,
                )
            )
    return pd.DataFrame(rows), sites


def read(h, year):
    if year == 2020:
        _, gp = validate_training(h)
        y, tpi, _, _, _, raw, meta = point_fields(h, gp, year)
        path = h / "conditional-check-692984b/year/result.npz"
        if digest(path) != CONTROL or np.isfinite(y[-2:]).any():
            raise ValueError("development sample")
        with np.load(path) as d:
            np.testing.assert_array_equal(d["ids"], meta[0])
            np.testing.assert_array_equal(
                d["ending"], np.datetime64("2020-01-01T01") + meta[3][:-2]
            )
            val = d["conditional"]
            return y[:-2], val[..., 0], val[..., 3], raw[:-2], tpi, d["ids"]
    inputs, source, sha, *_ = CASES[year]
    path = h / "conditional-transfer-97117fd" / str(year) / "conditional.npz"
    if digest(path) != TRIALS[year] or digest(sealed(h / source, "sample")) != sha:
        raise ValueError("changed point sample")
    d, _, good = checked(h.parent, h / inputs / "inputs.npz", h / source, "year", year)
    with np.load(path) as a:
        for k in ("ids", "ending_utc"):
            np.testing.assert_array_equal(d[k], a[k])
        if a["source"] != sha or a["table_sha"] != TRANSFER:
            raise ValueError("unverified predictions")
        val = a["values"]
    return (
        np.where(good, d["obs"], np.nan),
        val[..., 0],
        val[..., 3],
        d["station_rea"],
        d["tpi"],
        d["ids"],
    )


if __name__ == "__main__":
    h, year = Path(sys.argv[1]), int(sys.argv[2])
    scores, sites = diagnostics(*read(h, year))
    for key, df in [("scores", scores), ("sites", sites)]:
        df.to_csv(f"{key}-{year}.csv", mode="x", index=False)
    print(year, scores[scores.group == "valley"].round(4).to_string(index=False))
