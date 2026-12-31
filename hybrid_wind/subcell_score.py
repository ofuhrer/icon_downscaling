"""Compare point support against the unchanged archived vector on paired observations."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .daily import sealed
from .dense_score import speed_metrics
from .produce import digest
from .retain_holdout import HICAR
from .season_budget import SAMPLE, groups, read
from .season_sample import WAVES
from .season_score import losses, pair_scores
from .subcell import PATCH, quadrature
from .subcell_pilot import fine_grid
from .subcell_wind import distribute, nearest


def predictions(wind, targets, patch):
    # Sample using the same coordinates as the published 250 m verification.
    index = nearest(patch)
    site = np.arange(len(index))
    rank = quadrature(fine_grid(patch)["TPI_500M"])
    results = {"cell": wind}
    diagnostics = []
    for j, name in enumerate(("gp", "directional")):
        x = targets[:, j].astype(float)
        field = distribute(wind, x)
        residual = abs(field.mean(-2) - wind).max()
        if residual > 1e-10:
            raise ValueError("changed mean wind")
        local = field[:, site, index]
        results[name] = local
        ref = x.mean(2)
        small = x[:, site[:, None], rank].mean(2)
        approx = local * ((ref + 0.5) / (small + 0.5))[..., None]
        gain = (x[:, site, index] + 0.5) / (ref + 0.5)
        diagnostics.append(
            dict(
                method=name,
                max_closure_error=residual,
                minimum=gain.min(),
                median=np.median(gain),
                p99=np.quantile(gain, 0.99),
                maximum=gain.max(),
                rank5_mae=abs(small - ref).mean(),
                approx_speed_mae=abs(approx[..., 0] - local[..., 0]).mean(),
                approx_speed_max=abs(approx[..., 0] - local[..., 0]).max(),
            )
        )
    return results, diagnostics


def score(s, patch, targets, tpi):
    fields, checks = predictions(s["projected"], targets, patch)
    pd.DataFrame(checks).to_csv("diagnostics.csv", index=False)
    speed = {k: v[..., 0] for k, v in fields.items()}
    speed.update({k: s[k] for k in ("mlwind", "point_blend", "directional_point")})
    y = s["obs"]
    loss = losses(y, s["measured"], speed, fields)
    rows, pairs = [], []
    use = groups(tpi)
    for label, mask in use.items():
        for kind in ("gp", "directional"):
            comp = {
                metric: dict(
                    projected=models[kind], **{k: v for k, v in models.items() if k != kind}
                )
                for metric, models in loss.items()
            }
            subset = {
                metric: {k: v[:, mask] for k, v in models.items()}
                for metric, models in comp.items()
            }
            meta = {k: patch[k][mask] for k in ("e", "n")}
            for row in pair_scores(label, meta, subset):
                pairs.append(dict(candidate=kind, **row))
    for label, mask in {**use, **{k: s["ids"] == k for k in s["ids"]}}.items():
        for k, v in speed.items():
            rows.append(
                dict(
                    group=label, method=k, sites=mask.sum(), **speed_metrics(y[:, mask], v[:, mask])
                )
            )
    result = pd.DataFrame(rows)
    result.to_csv("scores.csv", index=False)
    pd.DataFrame(pairs).to_csv("pairs.csv", index=False)
    starts = (s["ending"] - np.timedelta64(1, "h")).astype("datetime64[D]")
    omit = []
    for day in np.unique(starts):
        valid = starts != day
        for label, sites in use.items():
            mask = sites & np.isfinite(y[valid]).any(0)
            for name in fields:
                scores = speed_metrics(y[valid][:, mask], speed[name][valid][:, mask])
                omit.append(
                    dict(excluded=day, group=label, method=name, sites=mask.sum(), **scores)
                )
    pd.DataFrame(omit).to_csv("omitted.csv", index=False)
    print(
        result[result.group.isin(use) & result.method.isin(["gp", "directional", "cell"])]
        .round(4)
        .to_string(index=False)
    )


def run(h):
    s = read(h / "season-comparison-c2ac122/both/sample.npz", SAMPLE)
    patch = read(h / "terrain-6036595/patch.npz", PATCH)
    p = read(h / "corridor-transfer-8893511/predictions-2019.npz", PREDICTIONS[2019])
    np.testing.assert_array_equal(patch["ids"], s["ids"])
    np.testing.assert_array_equal(p["ids"], s["ids"])
    ix = np.searchsorted(p["ending"], s["ending"])
    np.testing.assert_array_equal(p["ending"][ix], s["ending"])
    np.testing.assert_array_equal(p["obs"][ix], s["obs"])
    targets = []
    for k, day in enumerate(sorted(WAVES[0] + WAVES[1])):
        directory = h / ("subcell-6036597" if k == 0 else "subcell-6036598")
        path = directory / (day + ".npz")
        table = directory / "samples.sha256"
        if digest(table) != RECEIPTS[int(k != 0)]:
            raise ValueError("wrong subcell replay")
        d = read(
            path,
            dict((name, sha) for sha, name in (r.split() for r in table.read_text().splitlines()))[
                path.name
            ],
        )
        old = sealed(h / "season-results", day)
        if (
            d["hicar"] != HICAR
            or d["patch"] != PATCH
            or d["source"] != digest(old)
            or d["revision"] != "49cbe6d94e1e664cc29b1f8851838b87e5fb7404"
            or d["manifest"] != "06655d17210aeab4733e213492546c30643a38037dde82bb0f2c81d5020d2dee"
        ):
            raise ValueError("wrong pilot inputs")
        sl = slice(k * 24, (k + 1) * 24)
        with np.load(old) as f:
            np.testing.assert_array_equal(d["ending"], s["ending"][sl])
            np.testing.assert_array_equal(d["ids"], s["ids"])
            np.testing.assert_array_equal(f["wind"].transpose(0, 2, 1), s["projected"][sl])
            np.testing.assert_allclose(d["targets"][..., 12], f["targets"], rtol=0, atol=2e-5)
        targets.append(d["targets"])
    score(s, patch, np.concatenate(targets), p["tpi"])


RECEIPTS = (
    "c355c5789c6b1a25b907e6f4988c0f987e5f41075072727af41acb35f6ca9296",
    "8e4455e99e0148b1005e1a5cc2bcaf80c8638e73cb7c76e4ff7303ad4cf48e4a",
)

if __name__ == "__main__":
    run(Path(sys.argv[1]))
