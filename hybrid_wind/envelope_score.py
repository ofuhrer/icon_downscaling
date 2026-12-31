"""Compare packed national bounds with independent site reconstructions."""

from datetime import datetime
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .bounded_replay import REFERENCE
from .conditional import correct
from .conditional_grid_score import reference
from .daily import sealed
from .envelope_replay import calibration
from .holdout import MODEL, PLAN
from .interval_transfer import evaluate
from .portable import Frozen
from .produce import digest
from .retain_holdout import HICAR
from .spread import CASES, STEP
from .variance import intervals
from .year_samples import key, select

REV = "ce20bb2c1d85b44e48a0329395426cfea073d05c"
EARLY = "ed094654414ed672347e06841f5eb0a4154d59762bbf5dc53c89573ed3cbf0c4"
SELECTION = "59f0975401e31f2a8018cccb31439c9b721716184177863f5ac59d9c085531cb"


JOINT = "f58bd664e14f008acd6887d71560df336651a214"


def observations(h, day, sig):
    if day == "2005-01-01":
        folder = h / "opening-9d1a037"
        obs = folder / "observed.npz"
        speed = folder / "paired/samples.npz"
        job, sha = CASES[day]
        cells = sealed(h / f"intervals-{job}", "sample")
        if (
            sig["product"] != EARLY
            or digest(cells) != sha
            or digest(obs) != "f486bd406f754b397d4dfab0fcd7870a19a40c8817a5aa0ce4f03d9f21db6696"
            or digest(speed) != "b0c5202fbe1acf1966e415c9d8eb5325e769e91a55d073297f28d1a015806217"
        ):
            raise ValueError("wrong opening-day source")
        with np.load(cells) as a, np.load(obs) as b, np.load(speed) as s:
            for f in (b, s):
                np.testing.assert_array_equal(f["ids"], a["ids"])
                np.testing.assert_array_equal(f["ending_utc"][:24], a["ending_utc"])
            return dict(a, hybrid=s["hybrid"][:24, 0], obs=b["hourly"][:24])
    if day.startswith("2019"):
        root = h / "readback-6034987"
        manifest = root / "selection.json"
        plan = h / "quality-reserved-747e56d/plan-2019.npz"
        if digest(manifest) != SELECTION or digest(plan) != PLAN:
            raise ValueError("wrong verification split")
        date, sha, grid = select(manifest, datetime.fromisoformat(day), 1)[0]
        path = sealed(root / key(date), "sample")
        if digest(path) != sha or sig["product"] != grid:
            raise ValueError("changed holdout")
        with np.load(path) as a, np.load(plan) as p:
            rows = np.searchsorted(p["ending_utc"], a["ending_utc"])
            np.testing.assert_array_equal(p["ending_utc"][rows], a["ending_utc"])
            np.testing.assert_array_equal(p["ids"], a["ids"])
            if not p["margin"][rows].all() or a["posterior_sha"] != sig["posterior"]:
                raise ValueError("wrong calendar or posterior")
            return dict(a, obs=np.where(p["good"][rows], a["obs"], np.nan))
    d = reference(h, day)
    if d["product_sha"] != sig["product"] or d["posterior_sha"] != sig["posterior"]:
        raise ValueError("wrong control")
    return d


def overlap(a, b):
    t = np.searchsorted(a["ending_utc"], b["ending_utc"])
    x, y = (json.loads(str(f["signature"])) for f in (a, b))
    joint = x["revision"] == JOINT and x.get("mode") == "joint"
    expected = {2: 1, 24: 24} if joint else {24: 1}
    if (
        expected.get(len(a["ending_utc"])) != len(t)
        or y["revision"] != REV
        or y.get("mode", "separate") != "separate"
        or np.any(t >= len(a["ending_utc"]))
        or len(set(t)) != len(t)
    ):
        raise ValueError("wrong control window or revision")
    for k in (
        "hashes",
        "ending_utc",
        "hybrid",
        "conditional",
        "speed",
        "lower",
        "upper",
        "counts",
        "lag",
    ):
        np.testing.assert_array_equal(a[k][t], b[k])
    np.testing.assert_array_equal(a["bounds"][:, t], b["bounds"])
    np.testing.assert_array_equal(a["ids"], b["ids"])
    for k in ("product", "receipt", "posterior", "table", "fit", "hicar", "grid"):
        if x[k] != y[k]:
            raise ValueError("pilot source changed")


def score(h, folder, pilot=None):
    rev, pin, day, first, count, archive = (folder / "sources").read_text().splitlines()
    date = datetime.fromisoformat(day)
    sha, fit = calibration(date)
    table = (
        h / ("extra-check-958211d" if date.year == 2020 else "mast-transfer-93be8a6") / "tables.npz"
    )
    model = h / "portable-be2fa5e/frozen.npz"
    job, expected = REFERENCE["2023-01-01"]
    topo = sealed(h / f"conditional-{job}", "sample")
    if (
        rev not in (REV, JOINT)
        or pin != HICAR
        or digest(table) != sha
        or digest(model) != MODEL
        or digest(topo) != expected
        or archive != ("calendar_pilot_27e992e" if date.year == 2005 else "pilot_27e992e")
    ):
        raise ValueError("changed model or archive")
    with np.load(sealed(folder, "sample")) as f, np.load(topo) as g, np.load(table) as p:
        a = dict(f)
        np.testing.assert_array_equal(a["ids"], g["ids"])
        tpi = g["tpi"]
        fit_table = p[fit]
    sig = json.loads(str(a["signature"]))
    if (sig["revision"], sig["hicar"], sig["table"], sig["fit"], sig["first"], sig["count"]) != (
        rev,
        pin,
        sha,
        fit,
        int(first),
        int(count),
    ):
        raise ValueError("wrong signature")
    if (
        rev == JOINT
        and (sig.get("mode") != "joint" or int(first) != 0 or int(count) not in (2, 24))
    ) or (rev == REV and (int(count) not in (1, 24) or sig.get("mode", "separate") != "separate")):
        raise ValueError("unknown envelope protocol")
    d = observations(h, day, sig)
    rows = np.arange(int(first), int(first) + int(count))
    cols = np.flatnonzero(np.isin(a["ids"], d["ids"]))
    np.testing.assert_array_equal(a["ids"][cols], d["ids"])
    np.testing.assert_array_equal(a["ending_utc"], d["ending_utc"][rows])
    if len(rows) > 1:
        if not pilot:
            raise ValueError("compare against pilot")
        with np.load(sealed(pilot, "sample")) as b:
            overlap(a, b)
        print("matched control including full packed grid hashes")
    for k, old in (("speed", "gp"), ("hybrid", "hybrid")):
        np.testing.assert_array_equal(a[k][:, cols], d[old][rows])
    gp = Frozen(model)
    mu, sd = d["mu"][rows], d["sd"][rows]
    mean = gp.moments(mu, sd)[0]
    u, v = correct(fit_table, mean, d["rea"][rows], tpi[cols], mu, sd)
    center = gp.moments(u, v)[0]
    lo, hi = intervals(gp, u, v)
    for k, x in (("conditional", center), ("lower", lo), ("upper", hi)):
        np.testing.assert_allclose(a[k][:, cols], x, atol=2e-5, rtol=0)
    delta = d["hybrid"][rows].astype(float) - center
    exact = np.stack([(lo + np.minimum(delta, 0)).clip(min=0), hi + np.maximum(delta, 0)])
    saved = a["bounds"][:, :, cols]
    offset = (saved - exact) * np.array([-1, 1])[:, None, None]
    if not np.isfinite(offset).all() or offset.min() < -4e-5 or offset.max() > STEP + 4e-5:
        raise ValueError("invalid packed bounds")
    print(
        day,
        len(rows),
        len(cols),
        "outward error",
        offset.min(),
        offset.max(),
        "lag",
        a["lag"].sum(),
        "reports",
        a["counts"].min(),
        a["counts"].max(),
    )
    y = d["obs"][rows]
    records = []
    for group, mask in (
        ("all", True),
        ("high", tpi[cols] > 50),
        ("valley", tpi[cols] < -50),
        ("strong", y > 8),
    ):
        good = np.isfinite(y) & mask
        if not good.any():
            continue
        for label, (low, high) in (("original", exact), ("packed", saved)):
            records.append(
                dict(group=group, method=label, **evaluate(y[good], low[good], high[good]))
            )
    frame = pd.DataFrame(records)
    frame.to_csv("scores.csv", mode="x", index=False)
    print(frame.round(5).to_string(index=False))


if __name__ == "__main__":
    score(*map(Path, sys.argv[1:]))
