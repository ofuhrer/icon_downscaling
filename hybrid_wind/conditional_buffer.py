"""Remove nearby context reports from 2020 calibration and both point replays."""

from pathlib import Path
import sys

import numpy as np

from .conditional import correct, prepare
from .conditional_score import changes, distributions, report, validate_training
from .conditional_transfer import CASES, train
from .daily import sealed
from .network_spread import PLAN
from .point_year import selection
from .produce import digest
from .reference_scores import checked
from .replay import save
from .retain_holdout import HICAR

REV = "bda478b602809b7b0ffa382a929567183354b72f"


def verify_fit(gp, plan):
    with np.load("training.npz") as a, np.load(plan) as p:
        data = dict(a)
        for k in ("context", "buffered", "ids"):
            np.testing.assert_array_equal(data[k], p[k])
        if data["plan"] != PLAN or data["model"] != gp:
            raise ValueError("unverified model")
        if np.isfinite(data["residual"][:, ~p["buffered"]]).any():
            raise ValueError("local station entered training")
    return train(data)


def read(folder, mode, year, d, gp):
    if (folder / "sources").read_text().splitlines() != [
        REV,
        HICAR,
        d["inputs"].item(),
        mode,
        "buffered",
    ]:
        raise ValueError("unexpected buffered inputs")
    with np.load(sealed(folder, "sample")) as sample:
        f = dict(sample)
    times = np.arange(f"{year}-01-01T01", f"{year + 1}-01-01T01", dtype="datetime64[h]")
    rows = np.concatenate(selection(times, mode, year))
    if set(f) - {"mu", "sd"} != set(d) - {"dated", "observed", "lower", "upper", "mlwind"}:
        raise ValueError("unknown benchmark fields")
    for k in f.keys() - {"mu", "sd"}:
        v = d[k]
        np.testing.assert_array_equal(f[k], v[rows] if v.ndim and len(v) == len(d["obs"]) else v)
    if not np.isfinite(f["mu"] + f["sd"]).all() or np.min(f["sd"]) <= 0:
        raise ValueError("invalid uncertainty")
    np.testing.assert_allclose(gp.moments(f["mu"], f["sd"])[0], f["buffered"], atol=1e-8, rtol=0)
    print(year, mode, "matched original rows", len(rows))
    return f, rows


def evaluate(h, year, prior, folder=None):
    training, gp = validate_training(h)
    inputs, source, sha, *_ = CASES[year]
    if digest(sealed(h / source, "sample")) != sha:
        raise ValueError("wrong annual control")
    d, plan, good = checked(h.parent, h / inputs / "inputs.npz", h / source, "year", year)
    pilot, rows = read(prior, "pilot", year, d, gp)
    if folder is None:
        return
    full, ix = read(folder, "year", year, d, gp)
    for k in ["mu", "sd"]:
        np.testing.assert_array_equal(full[k][rows], pilot[k])
    table = verify_fit(training["model"], plan)
    raw, mean, tpi, mu, sd = (full[k] for k in ("station_rea", "buffered", "tpi", "mu", "sd"))
    a, b = correct(table, mean, raw, tpi, mu, sd)
    pred = distributions(gp, mean, raw, mu, sd, a, b)
    obs = np.where(good, d["obs"], np.nan)
    out = Path(str(year))
    out.mkdir(mode=0o700)
    save(
        out / "prediction.npz",
        table=table,
        speed=pred["conditional"][0],
        ids=d["ids"],
        ending_utc=d["ending_utc"],
        sample_sha=digest(sealed(folder, "sample")),
        training_sha=digest(Path("training.npz")),
    )
    report(obs, tpi, pred, {"year": np.ones(len(obs), bool)}, out)
    ci = changes(obs, pred, d["e"], d["n"], ix, year)
    ci.to_csv(out / "changes.csv", index=False, mode="x")
    print(ci.iloc[:2].round(5).to_string(index=False))


if __name__ == "__main__":
    op, path, *args = sys.argv[1:]
    if op in ("pilot", "year"):
        prepare(Path(path).parent, op == "pilot", buffered=True)
    elif op in ("2019", "2023"):
        evaluate(Path(path), int(op), *map(Path, args))
    else:
        raise ValueError("unknown mode")
