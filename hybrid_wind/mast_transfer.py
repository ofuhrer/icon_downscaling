"""Transfer three fixed calibration samples, holding contemporaneous inputs constant."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .additional_score import EXTRA, combine, load_standard
from .conditional import HOUR, correct
from .conditional_contrasts import TRIALS
from .conditional_grid import TRANSFER
from .conditional_score import changes, distributions, losses, validate_training
from .conditional_transfer import CASES, train
from .daily import sealed
from .exceedance import verify
from .network_spread import PLAN
from .produce import digest
from .reference_scores import checked
from .replay import save
from .valley_exposure import groups


def guard(ids, context, extra, excluded):
    learned = set(context) | set(extra)
    if (
        len(learned) != len(context) + len(extra)
        or learned & set(excluded)
        or not set(ids) <= set(excluded)
    ):
        raise ValueError("invalid training or exclusion set")


def run(h):
    data, gp = validate_training(h)
    folder = h / "conditional-transfer-97117fd"
    path = h / "extra-689e7db/extra.npz"
    plan = h / "quality-747e56d/plan-2020.npz"
    if (
        digest(path) != EXTRA
        or digest(plan) != PLAN
        or digest(folder / "calibration.npz") != TRANSFER
    ):
        raise ValueError("changed calibration input")
    with np.load(path) as x, np.load(plan) as p, np.load(folder / "calibration.npz") as ref:
        extra = x["ids"]
        full = combine(data, x)
        standard = load_standard(h, full, data, x, p)
        tables = dict(dated=train(data))
        np.testing.assert_array_equal(tables["dated"], ref["table"])
        for key, sample in [("expanded", full), ("standard", standard)]:
            tables[key] = train(dict(sample, ending=data["ending"]))
    save(Path("tables.npz"), **tables)
    meta = pd.read_csv(h / "stations_metadata.csv").set_index("station", verify_integrity=True)
    scores, deltas = [], []
    for year, (inputs, source, sha, *_) in CASES.items():
        prior = folder / str(year) / "conditional.npz"
        if digest(sealed(h / source, "sample")) != sha or digest(prior) != TRIALS[year]:
            raise ValueError("changed evaluation data")
        d, split, good = checked(h.parent, h / inputs / "inputs.npz", h / source, "year", year)
        guard(d["ids"], data["context"], extra, d["excluded"])
        np.testing.assert_array_equal(data["ids"], d["ids"])
        obs = np.where(good, d["obs"], np.nan)
        mean, raw, tpi = d["dated"], d["station_rea"], d["tpi"]
        mu, sd = verify(gp, mean, d["lower"], d["upper"])
        results = {}
        for key, table in tables.items():
            a, b = correct(table, mean, raw, tpi, mu, sd)
            results[key] = distributions(gp, mean, raw, mu, sd, a, b)["conditional"]
        with np.load(prior) as ref, np.load(split) as p:
            np.testing.assert_array_equal(ref["ids"], d["ids"])
            np.testing.assert_array_equal(ref["ending_utc"], d["ending_utc"])
            np.testing.assert_array_equal(ref["values"], np.stack(results["dated"], -1))
            np.testing.assert_array_equal(p["context"], data["context"])
            elevation = meta.loc[d["ids"], "station_elevation"].to_numpy()
            masks = groups(tpi, elevation, p["ground"])
            masks["high"] = tpi > 50
        for label, ix in masks.items():
            for key, values in results.items():
                loss = losses(obs[:, ix], tuple(v[:, ix] for v in values))
                scores.append(dict(year=year, group=label, method=key, sites=ix.sum(), **loss))
        rows = (d["ending_utc"] - np.datetime64(f"{year}-01-01T01")) // HOUR
        for key in ("expanded", "standard"):
            # changes() compares one trial with two references in the same draws.
            other = "standard" if key == "expanded" else "expanded"
            models = dict(conditional=results[key], gp=results["dated"], blend=results[other])
            diff = changes(obs, models, d["e"], d["n"], rows, year)
            diff["control"] = diff.control.replace({"gp": "dated", "blend": other})
            deltas.append(diff.assign(year=year, method=key))
        print(year, "reproduced reference, evaluated both alternatives", flush=True)
    pd.DataFrame(scores).to_csv("scores.csv", index=False, mode="x")
    pd.concat(deltas).to_csv("changes.csv", index=False, mode="x")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
