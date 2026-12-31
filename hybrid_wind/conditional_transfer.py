"""Apply a single frozen 2020 reporting-station table to the two reserved point replays."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional import HOUR, correct, learn
from .conditional_score import changes, distributions, report, validate_training
from .daily import sealed
from .exceedance import verify
from .holdout_score import VECTORS23
from .paired_years import common
from .produce import digest
from .reference_scores import checked
from .replay import save
from .vector_reference import POINT, POINT23
from .year_samples import VECTORS

CASES = {
    2019: ("point-reference-db4cad5", "point_year-6033949", POINT, "year-vector-d626002", VECTORS),
    2023: (
        "replica-input-1cd662c",
        "point_year-6034530",
        POINT23,
        "vectors-replay-2023-fa20355",
        VECTORS23,
    ),
}


def train(data):
    # The 2019 and 2020 calendars touch. Drop the entire first UTC week in 2020.
    t = data["ending"] - HOUR
    keep = (t >= np.datetime64("2020-01-08")) & (t < np.datetime64("2020-12-31T22"))
    if keep.sum() != 8590 or not np.all(np.diff(t) > np.timedelta64(0, "h")):
        raise ValueError("unexpected training window")
    table = learn(data, keep)
    print("training", t[keep][0], t[keep][-1], keep.sum(), round(table[2].sum()))
    return table


def compare_vectors(path, sha, d, estimates):
    if digest(path) != sha:
        raise ValueError("wrong vector archive")
    with np.load(path) as f:
        idx = np.flatnonzero(np.isin(d["ids"], f["ids"]))
        np.testing.assert_array_equal(d["ids"][idx], f["ids"])
        np.testing.assert_array_equal(d["ending_utc"], f["ending_utc"])
        np.testing.assert_array_equal(d["dated"][:, idx], f["dated"])
        _, x, y = np.moveaxis(f["measured"], -1, 0)
        u, v = f["u"].astype(float), f["v"].astype(float)
        mag = np.hypot(u, v)
        if not np.isfinite(mag).all() or np.min(mag) < 1e-6:
            raise ValueError("invalid REA-L vectors")
        rows = []
        for method, value in estimates.items():
            scale = value[:, idx] / mag
            err = np.hypot(u * scale - x, v * scale - y)
            rows.append(
                dict(
                    method=method,
                    n=np.isfinite(err).sum(),
                    mean=np.nanmean(err),
                    rmse=np.sqrt(np.nanmean(err**2)),
                )
            )
    return pd.DataFrame(rows)


def run(h):
    data, gp = validate_training(h)
    table = train(data)
    save(Path("calibration.npz"), table=table, model=data["model"], plan=data["plan"])
    records = []
    for year, (inputs, source, sha, archive, vector_sha) in CASES.items():
        if digest(sealed(h / source, "sample")) != sha:
            raise ValueError("unexpected station benchmark")
        d, plan, valid = checked(h.parent, h / inputs / "inputs.npz", h / source, "year", year)
        with np.load(plan) as p:
            np.testing.assert_array_equal(data["context"], p["context"])
        np.testing.assert_array_equal(data["ids"], d["ids"])
        if set(d["excluded"]) & set(data["context"]):
            raise ValueError("training station overlap")
        mean, raw, tpi = d["dated"], d["station_rea"], d["tpi"]
        obs = np.where(valid, d["obs"], np.nan)
        mu, sd = verify(gp, mean, d["lower"], d["upper"])
        a, b = correct(table, mean, raw, tpi, mu, sd)
        predictions = distributions(gp, mean, raw, mu, sd, a, b)
        site = dict(site=d["ids"], reports=valid.sum(0), tpi=tpi)
        estimates = {k: v[0] for k, v in predictions.items()}
        estimates.update(mlwind=d["mlwind"], point_blend=0.75 * d["mlwind"] + 0.25 * raw)
        for k, x in dict(obs=obs, **estimates).items():
            site[k] = np.nanmean(np.where(valid, x, np.nan), 0)
        folder = Path(str(year))
        folder.mkdir(mode=0o700)
        pd.DataFrame(site).to_csv(folder / "means.csv", index=False, mode="x")
        vectors = compare_vectors(h / archive / "vector_year.npz", vector_sha, d, estimates)
        vectors.to_csv(folder / "vectors.csv", mode="x", index=False)
        print(year, vectors.round(4).to_string(index=False))
        report(obs, tpi, predictions, {"year": np.ones(len(obs), bool)}, folder)
        rows = (d["ending_utc"] - np.datetime64(f"{year}-01-01T01")) // HOUR
        delta = changes(obs, predictions, d["e"], d["n"], rows, year)
        delta.to_csv(folder / "changes.csv", mode="x", index=False)
        print(
            delta[delta.control == "blend"][["metric", "better", "change", "low", "high"]]
            .round(6)
            .to_string(index=False)
        )
        save(
            folder / "conditional.npz",
            ending_utc=d["ending_utc"],
            ids=d["ids"],
            values=np.stack(predictions["conditional"], axis=-1),
            source=sha,
            table_sha=digest(Path("calibration.npz")),
        )
        records.append((d, valid, dict(obs=obs, **estimates)))
    first, second = records
    mask, keep = common(first[0], second[0], first[1], second[1])

    def avg(x):
        return np.nanmean(np.where(mask, x[: len(mask)], np.nan), 0)[keep]

    contrasts = {key: avg(second[2][key]) - avg(x) for key, x in first[2].items()}
    frame = pd.DataFrame(dict(site=first[0]["ids"][keep], **contrasts))
    frame.to_csv("differences.csv", index=False, mode="x")
    print(
        "matched changes",
        keep.sum(),
        mask[:, keep].sum(),
        {k: round(float(abs(v - contrasts["obs"]).mean()), 4) for k, v in contrasts.items()},
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]))
