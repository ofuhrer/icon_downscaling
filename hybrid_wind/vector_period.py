"""Account for sampled dates using the complete point control at the 19 vector stations."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .monthly_turn import point_winds
from .monthly_vectors import INTERIM, prepare
from .season_budget import expand, read
from .season_sampling import daily
from .season_score import losses
from .turning_proxy import fit, apply


def correction(known, ix, partial, sizes):
    """Pair each sampled loss with the complete site-specific control, including missingness."""
    observed = np.isfinite(known)
    count = observed.sum(0)
    if (
        not count.all()
        or len(known) != 24 * sum(sizes)
        or partial.shape != (len(ix), known.shape[1])
    ):
        raise ValueError("missing station or wrong calendar")
    np.testing.assert_array_equal(np.isfinite(partial), observed[ix])
    strata = np.repeat(np.arange(len(sizes)), sizes)
    np.testing.assert_array_equal(strata[ix[::24] // 24], np.repeat(np.arange(len(sizes)), 2))
    np.testing.assert_array_equal(
        ix.reshape(-1, 24) % 24, np.tile(np.arange(24), (2 * len(sizes), 1))
    )
    change = daily(np.where(observed[ix], partial - known[ix], 0.0)) / count
    delta, se = expand(change, sizes)
    return np.nanmean(known, 0) + delta, se, change


def measures(obs, models):
    metrics = losses(obs[..., 0], obs, {}, models)
    del metrics["speed"]
    norm = np.hypot(obs[..., 1], obs[..., 2])
    metrics["length_bias"] = {k: np.hypot(w[..., 1], w[..., 2]) - norm for k, w in models.items()}
    return metrics


def run(h, source, sha):
    sample = read(source, sha)
    label = "2019-partial" if sha == INTERIM else "2019-monthly"
    selected, d, ground, models = prepare(h, label, sample)
    a, wind = point_winds(h, 2019)
    keep = np.isin(d["ids"], a["ids"])
    np.testing.assert_array_equal(d["ids"][keep], a["ids"])
    np.testing.assert_array_equal(ground[keep], a["ground"])
    starts = (a["ending_utc"] - np.timedelta64(1, "h")).astype("datetime64[M]")
    use = np.isin(starts, (selected - np.timedelta64(1, "h")).astype("datetime64[M]"))
    sizes = np.unique(starts[use][::24], return_counts=True)[1]
    ends = a["ending_utc"][use]
    ix = np.searchsorted(ends, selected)
    np.testing.assert_array_equal(ends[ix], selected)
    obs = a["measured"][use]
    np.testing.assert_array_equal(obs[ix], d["measured"][:, keep])
    np.testing.assert_array_equal(wind[use][ix], models["point"][:, keep])
    table = fit(h)
    control = apply(table, wind[use], a["station_rea"][use])
    base = measures(obs, dict(point=wind[use], point_turn=control))
    fields = {
        k: models[k][:, keep].astype(float)
        for k in ("projected", "grid_blend", "corrected_blend", "adjusted")
    }
    fields["corrected_blend_turn"] = apply(
        table, fields["corrected_blend"], models["rea"][:, keep, 0]
    )
    sampled = measures(obs[ix], fields)
    rows, station = [], []
    for key, methods in sampled.items():
        known = base[key]["point_turn"]
        n = np.isfinite(known).sum(0)
        results = {k: correction(known, ix, v, sizes) for k, v in methods.items()}
        # A withheld series with known complete values tests the realized sampling error.
        results["sampled_point"] = correction(known, ix, base[key]["point"][ix], sizes)
        for name, v in base[key].items():
            results[name] = (
                np.nanmean(v, 0),
                np.zeros_like(n),
                np.zeros_like(results["projected"][2]),
            )
        for name, (score, se, changes) in results.items():
            station.append(
                pd.DataFrame(
                    dict(
                        method=name,
                        metric=key,
                        station=a["ids"],
                        standard=a["ground"],
                        n=n,
                        value=score,
                        se=se,
                    )
                )
            )
            for group, mask in (("all", np.ones_like(a["ground"])), ("10m", a["ground"])):
                diff = results["projected"][2] - changes
                rows.append(
                    dict(
                        group=group,
                        metric=key,
                        method=name,
                        n=n[mask].sum(),
                        sites=mask.sum(),
                        value=score[mask].mean(),
                        se=expand(changes[:, mask].mean(1), sizes)[1],
                        projected_minus=(results["projected"][0] - score)[mask].mean(),
                        contrast_se=expand(diff[:, mask].mean(1), sizes)[1],
                    )
                )
    df = pd.DataFrame(rows)
    df.to_csv("period.csv", mode="x", index=False)
    pd.concat(station).to_csv("sites.csv", mode="x", index=False)
    print(df.query("group=='10m' and metric=='vector'").round(5).to_string(index=False))


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
