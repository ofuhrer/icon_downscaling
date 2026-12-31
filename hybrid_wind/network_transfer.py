"""Replay the held-out years with alternative reporting networks, preserving actual weather."""

from pathlib import Path
import sys
import numpy as np

from .daily import sealed
from .flow_inputs import POINTS
from .holdout import MODEL, station_values
from .point_year import selection, PLANS, CALENDAR
from .portable import Frozen
from .produce import digest
from .publish import write_text
from .replay import save
from .splits import axis

MASK = "86c051bab3925201031bd316da67f0791029ac9dcdb789d5f97508cc11685bae"
HOUR = np.timedelta64(1, "h")


def standard(active, years):
    """Choose members by coverage alone, before looking at the validation winds."""
    if active.ndim != 2 or active.dtype != bool or years.shape != active.shape[:1]:
        raise ValueError("bad calendar")
    if not np.array_equal(np.unique(years), np.arange(2005, 2025)):
        raise ValueError("incomplete history")
    return np.all([active[years == year].mean(0) > 0.5 for year in range(2005, 2025)], axis=0)


def alternatives(y, early, fixed, ebk):
    if (
        y.ndim != 2
        or y.shape != early.shape
        or fixed.shape != y.shape[1:]
        or early.dtype != bool
        or fixed.dtype != bool
        or not 0 <= ebk < y.shape[1]
        or fixed[ebk]
        or early[:, ebk].any()
        or np.isinf(y).any()
    ):
        raise ValueError("wrong network or EBK index")
    without = y.copy()
    without[:, ebk] = np.nan
    return dict(
        dated=y, early=np.where(early, y, np.nan), fixed=np.where(fixed, y, np.nan), without=without
    )


def networks(mask, context, ends, y):
    t, active = mask["ending"], mask["active"]
    np.testing.assert_array_equal(
        t, np.arange("2005-01-01T01", "2025-01-01T01", dtype="datetime64[h]")
    )
    np.testing.assert_array_equal(context, mask["context"])
    ix = np.searchsorted(t, ends)
    np.testing.assert_array_equal(t[ix], ends)
    np.testing.assert_array_equal(active[ix], np.isfinite(y))
    year = (t - HOUR).astype("datetime64[Y]").astype(int) + 1970
    keep = standard(active, year)
    if keep.sum() != 19 or active[:, keep].sum(1).min() != 12:
        raise ValueError("changed majority network")
    (ebk,) = np.flatnonzero(context == "EBK")
    early = active[year == 2005]
    y0 = int(year[ix[0]])
    offsets = (ends - np.datetime64(f"{y0}-01-01T01")) // HOUR
    if y0 not in PLANS or len(early) != 8760 or offsets.min() < 0 or offsets.max() >= 8760:
        raise ValueError("expected a single non-leap transfer year")
    return alternatives(y, early[offsets], keep, ebk), keep, ebk


def weather(gp, ids, ends):
    from analysis.wind2020.extract import B, chunk

    x = B / "stations/x.zarr"
    sites = chunk(x, "station")
    ticks = axis(x, chunk)
    if (
        len(np.unique(ids)) != len(ids)
        or len(np.unique(sites)) != len(sites)
        or np.any(np.diff(ticks) <= 0)
    ):
        raise ValueError("overlap or duplicate station")
    cols = np.array([list(sites).index(s) for s in ids])
    requested = (ends - np.datetime64("2020-01-01T00")) // HOUR
    rows = np.searchsorted(ticks, requested)
    np.testing.assert_array_equal(ticks[rows], requested)
    out = np.stack([station_values(x, k, chunk, rows, cols) for k in gp.names], axis=-1)
    if not np.isfinite(out).all():
        raise ValueError("incomplete weather")
    return out


REFERENCE = {
    2019: "a19508f4f798f62e59399a3edc1ce48ace08eb40b775d4584faebf9fd734e508",
    2023: "d846d3c8319850e1e400189dc05088935f560bafb7df2f0a69033c1cb6dce9da",
}


def check_moments(ref, ids, ends, out):
    """The paired experiment must reproduce every speed and its station count."""
    np.testing.assert_array_equal(ids, ref["ids"])
    ix = np.searchsorted(ref["ending"], ends)
    np.testing.assert_array_equal(ref["ending"][ix], ends)
    for name in ("dated", "early", "fixed", "without"):
        for suffix in ("", "_n"):
            k = name + suffix
            np.testing.assert_array_equal(out[k], ref[k][ix])
        mu, sd = out[name + "_mu"], out[name + "_sd"]
        if (
            mu.shape != out[name].shape
            or sd.shape != mu.shape
            or not np.isfinite(mu + sd).all()
            or np.any(sd <= 0)
        ):
            raise ValueError("invalid posterior")
    unchanged = out["dated_n"] == out["without_n"]
    for suffix in ("_mu", "_sd"):
        np.testing.assert_array_equal(
            out["without" + suffix][unchanged], out["dated" + suffix][unchanged]
        )


def run(s, year, mode, pilot, *, moments=False):
    job, sha = POINTS[year]
    ref = sealed(s / "hybrid" / ("point_year-" + job), "sample")
    model = s / "hybrid-27e992e" / (MODEL + ".npz")
    mask = s / "hybrid-0ca3ede/archive-mask.npz"
    if [digest(p) for p in (ref, model, mask)] != [sha, MODEL, MASK]:
        raise ValueError("unexpected replay source")
    gp = Frozen(model)
    with np.load(ref) as f, np.load(mask) as m:
        src = s / "hybrid-db4cad5" / (str(f["inputs"]) + ".npz")
        if digest(src) != str(f["inputs"]) or not src.with_suffix(".npz.ready").is_file():
            raise ValueError("unverified observations")
        with np.load(src) as a:
            if a["calendar_sha"] != CALENDAR or a["plan_sha"] != PLANS[year]:
                raise ValueError("unexpected station plan")
            ids, context = a["ids"], a["context"]
            np.testing.assert_array_equal(ids, f["ids"])
            if set(context) & set(f["excluded"]):
                raise ValueError("leakage")
            ix = np.concatenate(selection(a["ending_utc"], mode, year))
            ends = a["ending_utc"][ix]
            np.testing.assert_array_equal(ends, f["ending_utc"][ix])
            cases, keep, ebk = networks(m, context, ends, a["y"][ix])
        n = len(context)
        features = weather(gp, np.r_[context, ids], ends)
        np.testing.assert_array_equal(
            features[:, n:, gp.names.index("NWP_WSPEED_10M_AV")], f["station_rea"][ix]
        )
        out = {}
        for key, y in cases.items():
            count = np.isfinite(y).sum(1)
            if count.min() < 10:
                raise ValueError("too few stations")
            dist = np.array(
                [
                    gp.predict(gp.condition(row[:n], obs, "observed"), row[n:])
                    for row, obs in zip(features, y, strict=True)
                ]
            )
            pred = dist[:, 0]
            if moments:
                out[key + "_mu"], out[key + "_sd"] = dist[:, 1], dist[:, 2]
            if not np.isfinite(pred).all():
                raise ValueError("missing forecasts")
            if key == "dated":
                np.testing.assert_array_equal(count, f["dated_count"][ix])
                np.testing.assert_allclose(pred, f["dated"][ix], rtol=0, atol=1e-8)
            if key == "without":
                absent = ~np.isfinite(cases["dated"][:, ebk])
                np.testing.assert_array_equal(pred[absent], out["dated"][absent])
            out[key] = pred
            out[key + "_n"] = count
            print(year, key, len(pred), count.min(), count.max(), flush=True)
        if moments:
            path = sealed(s / "hybrid/net-transfer-6036343", str(year))
            if digest(path) != REFERENCE[year]:
                raise ValueError("wrong network replay")
            with np.load(path) as ref:
                check_moments(ref, ids, ends, out)
            print(year, "posterior matches all archived network forecasts", flush=True)
        if mode == "year":
            with np.load(sealed(pilot, str(year))) as p:
                np.testing.assert_array_equal(ids, p["ids"])
                np.testing.assert_array_equal(context[keep], p["members"])
                test = np.searchsorted(ends, p["ending"])
                np.testing.assert_array_equal(ends[test], p["ending"])
                for k, v in out.items():
                    np.testing.assert_array_equal(v[test], p[k])
        path = Path(str(year) + ".npz")
        save(path, ids=ids, members=context[keep], ending=ends, reference=sha, **out)
        write_text(path.with_suffix(".sha256"), digest(path) + "  " + path.name + "\n")


if __name__ == "__main__":
    _, root, op, *prior = sys.argv
    moments = prior[:1] == ["--moments"]
    if moments:
        prior = prior[1:]
    if op not in ("year", "pilot") or len(prior) != int(op == "year"):
        raise ValueError("expected pilot or year with pilot directory")
    for yr in POINTS:
        run(Path(root), yr, op, Path(prior[0]) if prior else None, moments=moments)
