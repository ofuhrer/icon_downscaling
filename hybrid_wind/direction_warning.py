"""Can large turns from surface REA-L flag direction errors at held-out sites?"""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .monthly_vectors import prepare
from .point_year import PLANS
from .score_directions import angle_error
from .season_budget import read
from .terrain_support import SAMPLES


def errors(measured, models, threshold):
    """Use scalar speed for observation eligibility, vector components for angles."""
    obs = measured.astype(float)
    eligible = np.isfinite(obs).all(-1) & (obs[..., 0] >= threshold)
    valid = eligible & (np.hypot(obs[..., 1], obs[..., 2]) > 1e-6)
    for a in models.values():
        if a.shape != obs.shape or not np.isfinite(a[eligible]).all():
            raise ValueError("missing directional forecast")
        valid &= np.hypot(a[..., 1], a[..., 2]) > 1e-6

    def angles(a, b):
        out = np.full(valid.shape, np.nan)
        if valid.any():
            ua, va = a[valid, 1:].astype(float).T
            ub, vb = b[valid, 1:].astype(float).T
            out[valid] = angle_error(ua, va, ub, vb)
        return out

    turn = angles(models["projected"], models["rea"])
    return eligible, valid, turn > 45, {k: angles(obs, w) for k, w in models.items()}


def matched(valid, warn, angle, models):
    """Standardize small turns to the station and two vector lengths of the large turns."""
    y, site = np.where(valid)
    table = pd.DataFrame(dict(site=site, warned=warn[y, site], wrong=angle[y, site] > 90))
    for k in ("rea", "projected"):
        wind = models[k][y, site, 1:].astype(float)
        table[k] = np.floor(2 * np.hypot(*wind.T)).astype(int)
    by = ["site", "rea", "projected"]
    control = table[~table.warned].groupby(by).wrong.mean().rename("expected")
    sample = table[table.warned].join(control, on=by, how="inner", validate="m:1")
    if sample.empty:
        return {}
    return dict(
        matched=len(sample),
        matched_sites=sample.site.nunique(),
        matched_fraction=sample.wrong.mean(),
        matched_control=sample.expected.mean(),
    )


def score(period, data, ground, models):
    """Count matched reports. A strictly negative along-wind component is a reversal."""
    rows = []
    for threshold in (1.0, 2.5):
        eligible, valid, warn, err = errors(data["measured"], models, threshold)
        u, v = np.moveaxis(models["projected"][..., 1:].astype(float), -1, 0)
        weak = np.hypot(u, v) < 1
        for mast, keep in (("all", np.ones_like(ground)), ("10m", ground)):
            for group, subset in (
                ("all", valid),
                ("large", valid & warn),
                ("small", valid & ~warn),
                ("weak", valid & weak),
                ("other", valid & ~weak),
                ("either", valid & (weak | warn)),
                ("neither", valid & ~weak & ~warn),
                ("large_only", valid & ~weak & warn),
            ):
                mask = subset & keep
                if not mask.any():
                    continue
                for k, a in err.items():
                    v = a[mask]
                    extra = {}
                    if group == "large" and k == "projected":
                        extra = matched(valid & keep, warn, a, models)
                    rows.append(
                        dict(
                            period=period,
                            threshold=threshold,
                            masts=mast,
                            turn=group,
                            method=k,
                            n=len(v),
                            sites=mask.any(0).sum(),
                            dropped=(eligible & keep & ~valid).sum() if group == "all" else 0,
                            angle=v.mean(),
                            reversed=(v > 90).sum(),
                            fraction=(v > 90).mean(),
                            misses_fixed=((v <= 90) & (err["rea"][mask] > 90)).sum(),
                            misses_added=((v > 90) & (err["rea"][mask] <= 90)).sum(),
                            **extra,
                        )
                    )
    return rows


def run(h, opening=None):
    rows = []
    for year, (folder, sha) in SAMPLES.items():
        d = read(h / folder / "sample.npz", sha)
        label = f"{year}-monthly"
        _, _, ground, models = prepare(h, label, d)
        rows.extend(
            score(label, d, ground, {k: models[k] for k in ("rea", "adjusted", "projected")})
        )
    for day in ("2020-02-11", "2020-07-15"):
        _, d, ground, models = prepare(h, day)
        rows.extend(score(day, d, ground, {k: models[k] for k in ("rea", "hicar", "projected")}))
    if opening:
        path, sha = opening
        d = read(Path(path), sha)
        plan = read(h / "quality-reserved-747e56d/plan-2019.npz", PLANS[2019])
        np.testing.assert_array_equal(plan["ids"], d["ids"])
        np.testing.assert_array_equal(
            d["ending"], np.datetime64("2019-01-01T00") + np.arange(1, 241)
        )
        rows.extend(
            score("January", d, plan["ground"], {k: d[k] for k in ("rea", "adjusted", "projected")})
        )
    frame = pd.DataFrame(rows)
    frame.to_csv("directions.csv", index=False, mode="x")
    print(
        frame.query(
            "threshold == 2.5 and masts == 'all' and (turn == 'all' or method == 'projected')"
        )
        .round(3)
        .to_string(index=False)
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2:])
