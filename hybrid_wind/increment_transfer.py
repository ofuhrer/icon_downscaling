"""Check transfer at archived 2019 station columns, before the mass projection."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .bounded_replay import REFERENCE
from .conditional import correct
from .conditional_grid import TRANSFER
from .daily import sealed
from .dense_score import speed_metrics
from .holdout import MODEL
from .increment_screen import response
from .portable import Frozen
from .produce import bounded_target, digest
from .replay import save
from .stage_score import align
from .year_samples import START, select, quarters, key

SELECTION = "b207b6d3010dfc8b07495de92367fa16b79922f28ecb6c4cc0568e3c4ad14b71"
CASES = {
    "quarters": (
        "quarter-6034739-both-be98844",
        "c9bef7aa6af99c0e339ed15badfdf54703272c56ff7a2bb950cd28c30f6a68e2",
        6034742,
        "4a7fdb1b7ecd9a2b74853303871f87bad0ef8c5b14bbb1279e8e5b5e13bbafcf",
    ),
    "january": (
        "durable-6034359-2019-01-01-4-297e0a6",
        "6348c8ae317ac37f3f48a5db99a6a5025a9c967e74fca24bfaa56fe7587434a1",
        6034405,
        "afcda9bc23dde66edb20e4621cbf2aebd7be7d73eab582dd05e785030e2bff4f",
    ),
}


def restore(h, case):
    folder, sha, job, trace_sha = CASES[case]
    samples = h / "readback-6034739"
    plan = samples / "selection.json"
    path = h / folder / "paired.npz"
    trace = sealed(h / f"stages-{job}", "sample")
    if (digest(path), digest(trace), digest(plan)) != (sha, trace_sha, SELECTION):
        raise ValueError("wrong controls")
    with np.load(path) as ds, np.load(trace) as s:
        d = dict(ds)
        stages = align(s, d)
    days = quarters(plan, "both") if case == "quarters" else select(plan, START, 4)
    rows = []
    for day, expected, grid in days:
        sample = sealed(samples / key(day), "sample")
        if digest(sample) != expected:
            raise ValueError("wrong posterior")
        with np.load(sample) as a:
            if a["product_sha"] != grid or a["model_sha"] != MODEL:
                raise ValueError("wrong day")
            np.testing.assert_array_equal(d["ids"], a["ids"])
            rows.append({k: a[k] for k in ("ending_utc", "gp", "rea", "hybrid", "mu", "sd")})
    for k in rows[0]:
        a = np.concatenate([x[k] for x in rows])
        if k in d:
            np.testing.assert_array_equal(a, d[k])
        else:
            d[k] = a
    return d, stages


def predict(h, case):
    d, trace = restore(h, case)
    path = h / "conditional-transfer-97117fd/calibration.npz"
    model = h / "portable-be2fa5e/frozen.npz"
    if digest(path) != TRANSFER or digest(model) != MODEL:
        raise ValueError("model changed")
    job, sha = REFERENCE["2023-01-01"]
    terrain = sealed(h / f"conditional-{job}", "sample")
    if digest(terrain) != sha:
        raise ValueError("wrong cell topography")
    with np.load(terrain) as f, np.load(path) as p:
        np.testing.assert_array_equal(d["ids"], f["ids"])
        tpi = f["tpi"]
        table = p["table"]
    gp = Frozen(model)
    mean = gp.moments(d["mu"], d["sd"])[0]
    np.testing.assert_allclose(mean, d["gp"], atol=1e-5, rtol=0)
    a, b = correct(table, mean, d["rea"], tpi, d["mu"], d["sd"])
    center = gp.moments(a, b)[0].astype("f4")
    initial, adjusted = trace["initial"], trace["adjusted"]
    base = initial[..., 0]
    slope = response(initial, adjusted, d["gp"])
    chosen = bounded_target(base, d["gp"], center)
    fields = {}
    for name, target in [("original", d["gp"]), ("conditional", center), ("bounded", chosen)]:
        wind = initial + slope * (target - base)[..., None]
        if np.any(np.hypot(wind[..., 1], wind[..., 2]) > wind[..., 0] + 1e-8):
            raise ValueError("invalid mean")
        fields[name] = wind
    np.testing.assert_allclose(fields["original"], adjusted, atol=1e-10, rtol=0)
    return d, fields


def run(h, case):
    d, fields = predict(h, case)
    if case == "quarters":
        with np.load("january.npz") as a:
            for k, v in dict(ending_utc=d["ending_utc"], **fields).items():
                np.testing.assert_array_equal(a[k][:48], v[:48])
        print("exact January overlap")
    save(Path(case + ".npz"), ending_utc=d["ending_utc"], ids=d["ids"], **fields)
    rows = []
    _, u, v = np.moveaxis(d["measured"], -1, 0)
    for group, mask in [
        ("all", np.ones(48, bool)),
        ("valley", d["tpi"] < -50),
        ("high", d["tpi"] > 50),
    ]:
        use = mask & np.isfinite(d["obs"]).any(0)
        vec = use & np.isfinite(u + v)
        strong = use & (d["obs"] > 8)
        for name, wind in fields.items():
            mid, x, y = np.moveaxis(wind, -1, 0)
            rows.append(
                dict(
                    group=group,
                    method=name,
                    **speed_metrics(d["obs"][:, use], mid[:, use]),
                    strong=abs(mid - d["obs"])[strong].mean() if strong.any() else np.nan,
                    vector=np.hypot(x - u, y - v)[vec].mean(),
                )
            )
    frame = pd.DataFrame(rows)
    frame.to_csv(case + ".csv", index=False, mode="x")
    print(
        frame[["group", "method", "n", "mae", "bias", "strong", "hits", "miss", "false", "vector"]]
        .round(5)
        .to_string(index=False)
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
