"""Paired held-out comparison of interpolated GP with and without the bounded update."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional_grid import hours
from .conditional_grid_score import paired_daily, surface_controls
from .corridor_baseline import SAMPLES
from .corridor_check import assess
from .corridor_domain import NAMES
from .corridor_national_score import read
from .corridor_readback import JOBS
from .daily import sealed
from .dense_score import speed_metrics
from .envelope import STEP, envelope, pack_bounds
from .interval_transfer import evaluate
from .produce import digest
from .retain_holdout import HICAR

REV = "8c5605838704d9b424e93624455091dcbcc6035c"


def boundaries(edges, audit):
    """Verify exact previous counts, totals and threshold exceedances before differencing."""
    if edges.shape != audit.shape or edges.shape[1:] != (2, 5) or not np.isfinite(edges).all():
        raise ValueError("invalid hourly edge statistics")
    np.testing.assert_array_equal(edges[:, :, [0, 2, 4]], audit[:, :, [0, 2, 4]])
    means = edges[:, :, 1:3] / edges[:, :, 0, None]
    return means[:, 1] - means[:, 0]


def packed(ev, ix, wind):
    lo, hi = envelope(*(ev[k][ix].astype(float) for k in ("lower", "upper", "conditional")), wind)
    return pack_bounds(lo, hi, wind, np.ones_like(wind)).astype(float) * STEP


def run(root, folder):
    rev, hicar, day, mode = (folder / "sources").read_text().splitlines()
    ix = hours(mode)
    if (rev, hicar) != (REV, HICAR):
        raise ValueError("wrong baseline source")
    date, _, d, b, e = read(root, root / f"corridor-{JOBS[day]}")
    sample = sealed(folder, "sample")
    with (
        np.load(sample) as src,
        np.load(sealed(folder, "spatial")) as spatial,
        np.load(root / "corridor-6036049" / (day + ".npz")) as audit,
    ):
        s = dict(src)
        if (
            date != day
            or s["revision"] != rev
            or s["parent_sample"] != SAMPLES[day]
            or audit["sample"] != SAMPLES[day]
            or digest(sealed(root / f"corridor-{JOBS[day]}", "sample")) != SAMPLES[day]
            or s["update"] != "gp_only"
            or spatial["sample"] != digest(sample)
            or s["control_sha"] != b["control_sha"]
        ):
            raise ValueError("baseline or audit does not match")
        np.testing.assert_array_equal(s["ids"], b["ids"])
        for k in ("ending_utc", "speed", "control_speed", "control_u", "control_v"):
            np.testing.assert_array_equal(s[k], b[k][ix])
        data = {"ending_utc": s["ending_utc"]}
        for key in ("edges", "vector"):
            data[key + "_gp"], data[key + "_bounded"] = boundaries(spatial[key], audit[key][ix]).T
        pd.DataFrame(data).to_csv("spatial.csv", index=False, mode="x")
    obs, measured = d["obs"][ix], d["measured"][ix]
    pred = surface_controls(d, dict(s, conditional=s["speed"]), ix)
    pred["gp"] = pred.pop("trial")
    pred["trial"] = tuple(b["trial_" + k][ix] for k in NAMES)
    _, u, v = np.moveaxis(measured, -1, 0)
    pairs = paired_daily(d, obs, u, v, np.isfinite(u + v), pred)
    pd.concat(
        [
            pairs.assign(candidate="bounded"),
            paired_daily(
                d, obs, u, v, np.isfinite(u + v), dict(control=pred["control"], trial=pred["gp"])
            ).assign(candidate="gp"),
        ]
    ).to_csv("pairs.csv", index=False, mode="x")
    pred["bounded"] = pred.pop("trial")
    fields = {name: np.stack(w, -1) for name, w in pred.items()}
    scores = pd.DataFrame(assess(day, "projected", obs, measured, d["tpi"], fields))
    scores.to_csv("scores.csv", index=False, mode="x")
    rows = []
    sites = []
    for method in ("control", "gp", "bounded"):
        mid = pred[method][0]
        bounds = packed(e, ix, mid)
        if method == "bounded":
            np.testing.assert_allclose(bounds, e["bounds"][:, ix], rtol=0, atol=1e-10)
        for group, mask in (
            ("all", True),
            ("strong", obs > 8),
            ("strong_valley", (obs > 8) & (d["tpi"] < -50)),
        ):
            ok = mask & np.isfinite(obs)
            if ok.any():
                rows.append(
                    dict(
                        method=method,
                        group=group,
                        **evaluate(obs[ok], bounds[0][ok], bounds[1][ok]),
                    )
                )
        for j, name in enumerate(s["ids"]):
            if np.isfinite(obs[:, j]).any():
                sites.append(
                    dict(
                        method=method,
                        site=name,
                        tpi=d["tpi"][j],
                        **speed_metrics(obs[:, [j]], mid[:, [j]]),
                    )
                )
    pd.DataFrame(rows).to_csv("bounds.csv", index=False, mode="x")
    pd.DataFrame(sites).to_csv("sites.csv", index=False, mode="x")
    print(day, "peak and residual", s["peak"].max(), s["residual"].max())


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
