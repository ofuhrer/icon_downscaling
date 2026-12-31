"""Separate errors in the bulk and upper tail of observed and modelled wind climates."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .produce import digest
from .season_sample import WAVES
from .season_sampling import daily
from .verification_plan import annual_sets

SAMPLE = "877f36ec43c0f0f3cabd623725dfe8c2cf5fbe0c996e0bbe48eb52a9f198c0e4"
THRESHOLD = 8.0


def components(obs, pred):
    """Cap each series separately. Include false events and use the same valid denominator."""
    valid = np.isfinite(obs)
    if obs.ndim != 2 or pred.shape != obs.shape or not np.isfinite(pred[valid]).all():
        raise ValueError("missing prediction or misaligned series")
    y, x = [np.where(valid, a, 0.0).astype(float) for a in (obs, pred)]
    err = x - y
    capped = np.minimum(x, THRESHOLD) - np.minimum(y, THRESHOLD)
    return dict(
        bias=err,
        capped=capped,
        excess=err - capped,
        observed_strong=np.where(y > THRESHOLD, err, 0.0),
        hourly_mae=abs(err),
    )


def summarize(values):
    np.testing.assert_allclose(values["bias"], values["capped"] + values["excess"], atol=1e-12)
    return dict(
        **{k: v.mean() for k, v in values.items()},
        site_mae=abs(values["bias"]).mean(),
        capped_mae=abs(values["capped"]).mean(),
        excess_mae=abs(values["excess"]).mean(),
    )


def expand(values, sizes):
    """Estimate totals and SE from two days without replacement per ordered month.

    Each row is the contribution of one sampled day to the period statistic.
    Collapse sites *before* computing SE for the group to preserve common weather.
    """
    if (
        sizes.ndim != 1
        or np.any(sizes < 2)
        or not len(sizes)
        or len(values) != 2 * len(sizes)
        or not np.isfinite(values).all()
    ):
        raise ValueError("expected two finite contributions per stratum")
    scale = sizes.reshape((-1,) + (1,) * (values.ndim - 1))
    a, b = values[::2], values[1::2]
    total = (scale * (a + b) / 2).sum(0)
    se = np.sqrt((scale * (scale - 2) * ((a - b) / 2) ** 2).sum(0))
    return total, se


def groups(tpi):
    return dict(all=np.ones(len(tpi), bool), high=tpi > 50, valley=tpi < -50)


def exact(label, data, models, rows, sites):
    y = data["obs"]
    n = np.isfinite(y).sum(0)
    if np.any(n == 0):
        raise ValueError("empty station")
    for name, x in models.items():
        scores = {k: a.sum(0) / n for k, a in components(y, x).items()}
        for group, mask in groups(data["tpi"]).items():
            rows.append(
                dict(
                    period=label,
                    group=group,
                    method=name,
                    sites=mask.sum(),
                    n=n[mask].sum(),
                    **summarize({k: v[mask] for k, v in scores.items()}),
                )
            )
        sites.append(
            pd.DataFrame(
                dict(
                    period=label,
                    station=data["ids"],
                    tpi=data["tpi"],
                    method=name,
                    n=n,
                    observed=np.nanmean(y.astype(float), 0),
                    **scores,
                )
            )
        )


def comparison(point, sample, models):
    """Estimate only the four sampled months. Use the dated point blend as control."""
    ends = point["ending"]
    np.testing.assert_array_equal(
        ends, np.arange("2019-01-01T01", "2020-01-01T01", dtype="datetime64[h]")
    )
    _, keep, _ = annual_sets(ends, np.isfinite(point["obs"]))
    if keep.sum() != 31:
        raise ValueError("different reporting population")
    days = np.array(sorted(WAVES[0] + WAVES[1]), dtype="datetime64[D]")
    months, counts = np.unique(days.astype("datetime64[M]"), return_counts=True)
    if len(months) != 4 or not np.all(counts == 2) or len(np.unique(days)) != 8:
        raise ValueError("incorrect sample")
    hours = (days[:, None] + np.arange(1, 25).astype("timedelta64[h]")).ravel()
    np.testing.assert_array_equal(sample["ending"], hours)
    np.testing.assert_array_equal(sample["ids"], point["ids"])
    starts = (ends - np.timedelta64(1, "h")).astype("datetime64[M]")
    full = np.isin(starts, months)
    sizes = np.array([(starts[::24] == m).sum() for m in months])
    ix = np.searchsorted(ends[full], hours)
    np.testing.assert_array_equal(ends[full][ix], hours)
    np.testing.assert_array_equal(point["obs"][full][ix], sample["obs"])
    for k, key in (("directional", "directional_point"), ("mlwind", "mlwind")):
        np.testing.assert_array_equal(point[k][full][ix], sample[key])

    y = point["obs"][full][:, keep]
    n = np.isfinite(y).sum(0)
    aux = components(y, point["blend"][full][:, keep])
    fixed = {k: v.sum(0) / n for k, v in aux.items()}
    # One complete target with known truth for a realized sampling check.
    known = components(y, point["directional"][full][:, keep])
    sampled = {k: components(y[ix], x[:, keep]) for k, x in models.items()}
    records, sites = [], []
    for group, mask in groups(point["tpi"][keep]).items():

        def add(name, values, uncertainty):
            summary = summarize({k: v[mask] for k, v in values.items()})
            records.append(
                dict(
                    group=group,
                    sites=mask.sum(),
                    n=n[mask].sum(),
                    method=name,
                    **summary,
                    **uncertainty,
                )
            )

        truth = {k: v.sum(0) / n for k, v in known.items()}
        add("directional_known", truth, {})
        add("blend_known", fixed, {})
        for name in ("directional_point", "directional_cell", "adjusted", "projected"):
            correction = {k: daily(v - aux[k][ix]) / n for k, v in sampled[name].items()}
            values = {k: fixed[k] + expand(v, sizes)[0] for k, v in correction.items()}
            uncertainty = {
                k + "_se": expand(v[:, mask].mean(1), sizes)[1] for k, v in correction.items()
            }
            add(name, values, uncertainty)
            if group == "all":
                sites.append(
                    pd.DataFrame(
                        dict(
                            station=point["ids"][keep],
                            method=name,
                            n=n,
                            observed=np.nanmean(y.astype(float), 0),
                            known_point_bias=truth["bias"],
                            bias_se=expand(correction["bias"], sizes)[1],
                            **values,
                        )
                    )
                )
        for candidate, name in [
            ("directional_cell", "directional_point"),
            ("adjusted", "directional_cell"),
            ("projected", "directional_point"),
            *(("projected", k) for k in ("adjusted", "corrected_blend", "mlwind", "point_blend")),
        ]:
            row = dict(
                group=group, sites=mask.sum(), n=n[mask].sum(), method=candidate + "_minus_" + name
            )
            for k, v in sampled[candidate].items():
                paired = daily(v - sampled[name][k]) / n
                row[k], row[k + "_se"] = expand(paired[:, mask].mean(1), sizes)
            records.append(row)
    return pd.DataFrame(records), pd.concat(sites)


def read(path, sha):
    if not path.with_suffix(".npz.ready").is_file() or digest(path) != sha:
        raise ValueError("changed or incomplete source")
    with np.load(path) as p:
        return {k: p[k] for k in p.files}


def calendar_mask(data, year):
    """Include absent timestamps in the calendar denominators for both transfer years."""
    ends = np.arange(f"{year}-01-01T01", f"{year + 1}-01-01T01", dtype="datetime64[h]")
    times = data["ending"]
    if (
        not len(times)
        or not np.all(times[1:] > times[:-1])
        or times[0] < ends[0]
        or times[-1] > ends[-1]
    ):
        raise ValueError("unordered or out-of-year interval")
    ix = np.searchsorted(ends, times)
    np.testing.assert_array_equal(ends[ix], times)
    valid = np.zeros((len(ends), len(data["ids"])), bool)
    valid[ix] = np.isfinite(data["obs"])
    return ends, valid


def persistence(sites, common):
    """Compare annual errors at common IDs without passing labels between years."""
    records = []
    for method in ("directional", "blend", "mlwind"):
        for term in ("bias", "capped", "excess"):
            by_year = sites[sites.method.eq(method) & sites.period.isin(["2019", "2023"])].pivot(
                index="station", columns="period", values=term
            )
            if by_year.isna().any().any() or len(by_year) != 48:
                raise ValueError("unmatched station means")
            for group, frame in [("all", by_year), ("monthly", by_year.loc[sorted(common)])]:
                a, b = frame["2019"], frame["2023"]
                records.append(
                    dict(
                        method=method,
                        term=term,
                        group=group,
                        n=len(a),
                        same_sign=(a * b > 0).sum(),
                        correlation=a.corr(b),
                        change=abs(a - b).mean(),
                        mae2019=abs(a).mean(),
                        mae2023=abs(b).mean(),
                    )
                )
    return pd.DataFrame(records)


def run(h):
    rows, sites = [], []
    s = read(h / "season-comparison-c2ac122/both/sample.npz", SAMPLE)
    transfer = {}
    for year in (2019, 2020, 2023):
        tag = "development" if year == 2020 else "transfer"
        p = read(h / f"corridor-{tag}-8893511/predictions-{year}.npz", PREDICTIONS[year])
        models = {k: p[k] for k in ("directional", "mlwind", "blend", "hicar") if k in p}
        exact(str(year), p, models, rows, sites)
        if year != 2020:
            transfer[year] = p
        if year == 2019:
            models = {
                k: s[k][..., 0] for k in ("background", "adjusted", "projected", "corrected_blend")
            }
            models.update(
                {
                    k: s[k]
                    for k in ("point_blend", "mlwind", "directional_point", "directional_cell")
                }
            )
            table, station = comparison(p, s, models)
            table.to_csv("period.csv", index=False)
            station.to_csv("period_sites.csv", index=False)
            exact("sample", dict(s, tpi=p["tpi"]), models, rows, sites)
    pd.DataFrame(rows).to_csv("components.csv", index=False)
    pd.concat(sites).to_csv("sites.csv", index=False)
    a, b = transfer[2019], transfer[2023]
    for key in ("ids", "tpi"):
        np.testing.assert_array_equal(a[key], b[key])
    ends, valid = calendar_mask(a, 2019)
    _, other = calendar_mask(b, 2023)
    np.testing.assert_array_equal(a["ending"], ends)
    np.testing.assert_array_equal(b["ending"], np.datetime64("2023-01-01T01") + np.arange(8758))
    paired = valid & other
    keep = annual_sets(ends, paired)[1]
    if keep.sum() != 23 or paired[:, keep].sum() != 199838:
        raise ValueError("changed common calendar")
    paired_sites = []
    for year, data in transfer.items():
        mask = paired[: len(data["ending"])]
        obs = np.where(mask, data["obs"], np.nan)
        exact(
            str(year),
            dict(data, obs=obs),
            {k: data[k] for k in ("directional", "blend", "mlwind")},
            [],
            paired_sites,
        )
    shared = pd.concat(paired_sites)
    shared.to_csv("paired_sites.csv", index=False)
    persistence(shared, set(a["ids"][keep])).to_csv("persistence.csv", index=False)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
