"""Test the archived daily bounds against independent 2019 station calculations."""

import argparse
from datetime import datetime
import json
from pathlib import Path

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import inspect
from .daily import sealed
from .edges import product
from .envelope import NAMES, STEP, ANNUAL
from .envelope_archive import audit, signature
from .holdout import MODEL
from .joint_product import process
from .operational import locate
from .produce import digest
from .publish import write_text
from .replay import save
from .retain_holdout import check_binding, readback
from .year_samples import key, select, verify

ARCHIVE = "pilot_27e992e"


def extract(root, day, pins):
    if day.year != 2019 or day.hour or day.minute or day.second or day.microsecond:
        raise ValueError("expected a 2019 verification day")
    wind = product(root / ARCHIVE, day)
    if pins:
        path = process(root, ARCHIVE, day, *pins)
    else:
        path = root / "envelope_8979f58" / ARCHIVE / key(day) / "envelope.nc"
        if audit(path, wind, signature(wind, day)) != json.loads(
            path.with_suffix(".json").read_text()
        ):
            raise ValueError("invalid pilot receipt")
    folder = root / "holdout_27e992e" / key(day)
    sample = sealed(folder, "sample")
    src = (folder / "sources").read_text().splitlines()
    receipt = json.loads(wind.with_suffix(".json").read_text())
    with np.load(sample) as a, nc.Dataset(path) as f:
        check_binding(day, src, a, receipt, inspect(wind)[0])
        readback(wind, a)
        i, dx = locate(field(f["x"]), a["e"])
        j, dy = locate(field(f["y"]), a["n"])
        if not ((dx > 0) & (dy > 0)).all():
            raise ValueError("out of bounds")
        bounds = np.stack(
            [np.stack([f[k][hour].filled(np.nan)[j, i] for hour in range(24)]) for k in NAMES]
        )
        if not np.isfinite(bounds).all():
            raise ValueError("missing bounds at verification station")
        out = Path("bounds.npz")
        if out.exists():
            raise FileExistsError(out)
        save(
            out,
            bounds=bounds,
            ids=a["ids"],
            ending_utc=a["ending_utc"],
            sample=digest(sample),
            wind=receipt["sha256"],
            signature=f.signature,
            envelope=digest(path),
        )
    write_text(out.with_suffix(".sha256"), digest(out) + "  bounds.npz\n")
    print("verified pairs", bounds[0].size, digest(out))


def endpoints(saved, lo, hi, center, wind):
    delta = wind.astype(float) - center
    exact = np.stack([(lo + np.minimum(delta, 0)).clip(min=0), hi + np.maximum(delta, 0)])
    if saved.shape != exact.shape:
        raise ValueError("wrong endpoint dimensions")
    error = (saved - exact) * np.array([-1, 1])[:, None, None]
    if not np.isfinite(error).all() or error.min() < -4e-5 or error.max() > STEP + 4e-5:
        raise ValueError("bounds disagree with held-out posterior")
    return exact, error


def score(root, samples, extract_dir, day):
    import pandas as pd
    from .bounded_replay import REFERENCE
    from .conditional import correct
    from .interval_transfer import evaluate
    from .portable import Frozen
    from .variance import intervals

    h = root / "hybrid"
    subset = select(samples / "selection.json", day, 1)
    _, sample, grid = subset[0]
    verify(root, samples, subset)
    model = h / "portable-be2fa5e/frozen.npz"
    job, expected = REFERENCE["2023-01-01"]
    topo = sealed(h / f"conditional-{job}", "sample")
    tables = h / "mast-transfer-93be8a6/tables.npz"
    if (digest(model), digest(topo), digest(tables)) != (MODEL, expected, ANNUAL):
        raise ValueError("wrong validation inputs")
    gp = Frozen(model)
    with (
        np.load("paired.npz") as d,
        np.load(sealed(samples / key(day), "sample")) as a,
        np.load(sealed(extract_dir, "bounds")) as b,
        np.load(topo) as g,
        np.load(tables) as t,
    ):
        sig = json.loads(str(b["signature"]))
        if (
            b["wind"] != grid
            or b["sample"] != sample
            or sig["product"] != grid
            or sig["posterior"] != a["posterior_sha"]
            or sig["table"] != ANNUAL
            or sig["fit"] != "expanded"
            or (sig["first"], sig["count"]) != (0, 24)
        ):
            raise ValueError("different statistics or verification sample")
        for k in ("ids", "ending_utc"):
            np.testing.assert_array_equal(b[k], d[k])
        np.testing.assert_array_equal(d["ids"], g["ids"])
        mu, sd = a["mu"], a["sd"]
        mean = gp.moments(mu, sd)[0]
        np.testing.assert_allclose(d["gp"], mean, rtol=0, atol=1e-5)
        u, v = correct(t["expanded"], mean, d["rea"], g["tpi"], mu, sd)
        exact, err = endpoints(b["bounds"], *intervals(gp, u, v), gp.moments(u, v)[0], d["hybrid"])
        print(day.date(), "archive", b["envelope"], "outward error", err.min(), err.max())
        rows = []
        obs = d["obs"]
        for group, mask in (
            ("all", True),
            ("high", d["tpi"] > 50),
            ("valley", d["tpi"] < -50),
            ("strong", obs > 8),
        ):
            ok = mask & np.isfinite(obs)
            if not ok.any():
                continue
            for name, (lwr, upr) in (("original", exact), ("packed", b["bounds"])):
                rows.append(dict(group=group, method=name, **evaluate(obs[ok], lwr[ok], upr[ok])))
    frame = pd.DataFrame(rows)
    frame.to_csv("bounds.csv", mode="x", index=False)
    print(frame.round(5).to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="op", required=True)
    a = sub.add_parser("extract")
    a.add_argument("root", type=Path)
    a.add_argument("day", type=datetime.fromisoformat)
    a.add_argument("--pins", nargs=3, metavar=("INFERENCE", "MANIFEST", "WRITER"))
    b = sub.add_parser("score")
    b.add_argument("root", type=Path)
    b.add_argument("samples", type=Path)
    b.add_argument("extract_dir", type=Path)
    b.add_argument("day", type=datetime.fromisoformat)
    args = vars(parser.parse_args())
    {"extract": extract, "score": score}[args.pop("op")](**args)
