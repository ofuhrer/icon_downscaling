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
        for name in ("directional_point", "adjusted", "projected"):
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
        for name in ("adjusted", "corrected_blend", "mlwind", "point_blend"):
            row = dict(
                group=group, sites=mask.sum(), n=n[mask].sum(), method="projected_minus_" + name
            )
            for k, v in sampled["projected"].items():
                paired = daily(v - sampled[name][k]) / n
                row[k], row[k + "_se"] = expand(paired[:, mask].mean(1), sizes)
            records.append(row)
    return pd.DataFrame(records), pd.concat(sites)


def read(path, sha):
    if not path.with_suffix(".npz.ready").is_file() or digest(path) != sha:
        raise ValueError("changed or incomplete source")
    with np.load(path) as p:
        return {k: p[k] for k in p.files}


def run(h):
    rows, sites = [], []
    s = read(h / "season-comparison-c2ac122/both/sample.npz", SAMPLE)
    for year in (2019, 2020, 2023):
        tag = "development" if year == 2020 else "transfer"
        p = read(h / f"corridor-{tag}-8893511/predictions-{year}.npz", PREDICTIONS[year])
        models = {k: p[k] for k in ("directional", "mlwind", "blend", "hicar") if k in p}
        exact(str(year), p, models, rows, sites)
        if year == 2019:
            models = {
                k: s[k][..., 0] for k in ("background", "adjusted", "projected", "corrected_blend")
            }
            models.update({k: s[k] for k in ("point_blend", "mlwind", "directional_point")})
            table, station = comparison(p, s, models)
            table.to_csv("period.csv", index=False)
            station.to_csv("period_sites.csv", index=False)
            exact("sample", dict(s, tpi=p["tpi"]), models, rows, sites)
    pd.DataFrame(rows).to_csv("components.csv", index=False)
    pd.concat(sites).to_csv("sites.csv", index=False)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
