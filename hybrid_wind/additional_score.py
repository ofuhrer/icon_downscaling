"""Hold network and quarter exclusions fixed while enlarging the calibration sample."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional import HOUR, blocks, correct, learn
from .conditional_score import changes, distributions, losses, validate_training
from .conditional_sparse import CONTROL
from .exceedance import point_fields
from .network_spread import PLAN
from .produce import digest
from .replay import save

EXTRA = "369082d7b5cd536206923fa306b86449d682c432aef96b7cced6c187a7f06044"


def combine(d, x):
    np.testing.assert_array_equal(d["ending"], x["ending"])
    if len(set(x["ids"])) != len(x["ids"]) or set(x["ids"]) & (set(d["context"]) | set(d["ids"])):
        raise ValueError("duplicated station")
    data = {k: np.column_stack([d[k], x[k]]) for k in ("mean", "raw", "residual")}
    data["tpi"] = np.r_[d["tpi"], x["tpi"]]
    return data


def standard(data, ids, metadata):
    """Filter the residuals by installation, leaving the GP inputs unchanged."""
    rows = metadata.loc[ids]
    keep = (rows.height_above_ground.eq(10) & rows.height_on_roof.eq(0)).to_numpy()
    if len(set(ids)) != len(ids) or not keep.any() or len(keep) != len(data["tpi"]):
        raise ValueError("invalid standard subset")
    print(
        "standard, active, reports",
        keep.sum(),
        np.isfinite(data["mean"][:, keep]).any(0).sum(),
        np.isfinite(data["mean"][:, keep]).sum(),
    )
    return dict(tpi=data["tpi"][keep], **{k: data[k][:, keep] for k in ("mean", "raw", "residual")})


def load_standard(h, full, d, x, plan):
    meta = h / "stations_metadata.csv"
    if digest(meta) != plan["inputs"][-2]:
        raise ValueError("unverified mast metadata")
    return standard(
        full,
        np.r_[d["context"], x["ids"]],
        pd.read_csv(meta).set_index("station", verify_integrity=True),
    )


def run(h, ground_only=False):
    d, gp = validate_training(h)
    extra = h / "extra-689e7db/extra.npz"
    ref = h / "conditional-check-692984b/year/result.npz"
    plan = h / "quality-747e56d/plan-2020.npz"
    if (digest(extra), digest(ref), digest(plan)) != (EXTRA, CONTROL, PLAN):
        raise ValueError("unverified data")
    obs, tpi, speed, mu, sd, raw, meta = point_fields(h, gp, 2020)
    ids, e, n, rows, year = meta
    obs, speed, mu, sd, raw, rows = (a[:-2] for a in (obs, speed, mu, sd, raw, rows))
    np.testing.assert_array_equal(d["ending"], np.datetime64("2020-01-01T01") + rows * HOUR)
    with np.load(extra) as x, np.load(ref) as old, np.load(plan) as p:
        for v in (d, p, old):
            np.testing.assert_array_equal(v["ids"], ids)
        np.testing.assert_array_equal(old["ending"], d["ending"])
        base = tuple(np.moveaxis(old["conditional"], -1, 0))
        blend = tuple(np.moveaxis(old["blend"], -1, 0))
        full = combine(d, x)
        if ground_only:
            full = load_standard(h, full, d, x, p)
        groups = {
            "all": np.ones(len(ids), bool),
            "ground": p["ground"],
            "smn": p["smn"],
            "partners": ~p["smn"],
            "high": tpi > 50,
            "valley": tpi < -50,
        }
    a, b = np.full_like(mu, np.nan), np.full_like(sd, np.nan)
    fits = {}
    for j, (train, test) in enumerate(blocks(d["ending"]), 1):
        table = learn(full, train)
        fits[f"q{j}"] = table
        a[test], b[test] = correct(table, speed[test], raw[test], tpi, mu[test], sd[test])
    trial = distributions(gp, speed, raw, mu, sd, a, b)["conditional"]
    save(Path("tables.npz"), **fits)
    save(Path("result.npz"), ids=ids, ending=d["ending"], values=np.stack(trial, -1))
    scores = []
    for key, mask in groups.items():
        for name, values in [("dated", base), ("standard" if ground_only else "expanded", trial)]:
            scores.append(
                dict(
                    group=key,
                    method=name,
                    **losses(obs[:, mask], tuple(x[:, mask] for x in values)),
                )
            )
    df = pd.DataFrame(scores)
    df.to_csv("scores.csv", index=False, mode="x")
    print(
        df[
            [
                "group",
                "method",
                "mae",
                "bias",
                "mean_error",
                "hits",
                "false",
                "coverage",
                "score",
                "brier",
            ]
        ]
        .round(5)
        .to_string(index=False)
    )
    ci = changes(obs, dict(gp=base, blend=blend, conditional=trial), e, n, rows, year)
    ci["control"] = ci.control.replace({"gp": "dated"})
    ci.to_csv("changes.csv", index=False, mode="x")
    print(
        ci[ci.control == "dated"][["metric", "better", "change", "low", "high"]]
        .round(5)
        .to_string(index=False)
    )


if __name__ == "__main__":
    if sys.argv[2:] not in ([], ["standard"]):
        raise ValueError("expected standard or no option")
    run(Path(sys.argv[1]), len(sys.argv) > 2)
