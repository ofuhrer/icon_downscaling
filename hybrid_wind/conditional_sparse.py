"""Isolate the effect of a 2005 reporting mask with 2020 weather and frozen quarter fits."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .conditional import DAYS, HOUR, blocks, correct
from .conditional_grid import FOLDS
from .conditional_score import changes, distributions, report, validate_training
from .exceedance import point_fields
from .produce import digest
from .replay import save

CONTROL = "c4b8217afc9765adf1a9ff9ab98d17d26262667019a7e61e8bee6483bf83c874"


def effects(sparse, dense):
    """Use predictions at all eligible hours, regardless of target reporting."""
    records = []
    for key in ("gp", "blend", "conditional"):
        delta = dense[key][0] - sparse[key][0]
        if delta.ndim != 2 or not np.isfinite(delta).all():
            raise ValueError("incomplete reporting mask comparison")
        sites = delta.mean(0)
        records.append(
            dict(
                method=key,
                mae=abs(delta).mean(),
                mean=sites.mean(),
                mean_abs=abs(sites).mean(),
                minimum=sites.min(),
                maximum=sites.max(),
                over_01=(abs(sites) > 0.1).sum(),
            )
        )
    return pd.DataFrame(records)


def run(h, pilot):
    training, gp = validate_training(h)
    base = h / "conditional-check-692984b/year"
    if digest(base / "tables.npz") != FOLDS or digest(base / "result.npz") != CONTROL:
        raise ValueError("wrong development table or target")
    obs, tpi, speed, mu, sd, raw, meta = point_fields(h, gp, 2020)
    ids, e, n, rows, year = meta
    if np.isfinite(obs[-2:]).any():
        raise ValueError("unexpected observations at excluded boundary")
    ends = training["ending"]
    np.testing.assert_array_equal(ids, training["ids"])
    np.testing.assert_array_equal(np.datetime64("2020-01-01T01") + rows[:-2], ends)
    check = np.isin((ends - HOUR).astype("datetime64[D]"), DAYS)
    ix = np.flatnonzero(check if pilot else np.ones_like(check))
    obs, raw = obs[ix], raw[ix]
    with np.load(h / "network-width-1fbb78a/year.npz") as d:
        early = np.moveaxis(d["early"][ix], 1, 0)
        counts = d["early_count"][ix]
        print("reports", counts.min(), counts.mean(), counts.max())
    with np.load(base / "tables.npz") as f:
        folds = [(test[ix], f[f"q{j}"]) for j, (_, test) in enumerate(blocks(ends), 1)]

    def calculate(mean, loc, scale):
        a, b = np.full_like(loc, np.nan), np.full_like(scale, np.nan)
        for use, table in folds:
            if use.any():
                a[use], b[use] = correct(table, mean[use], raw[use], tpi, loc[use], scale[use])
        return distributions(gp, mean, raw, loc, scale, a, b)

    dense = calculate(speed[ix], mu[ix], sd[ix])
    with np.load(base / "result.npz") as ref:
        np.testing.assert_array_equal(ids, ref["ids"])
        np.testing.assert_array_equal(ends, ref["ending"])
        for k, v in dense.items():
            np.testing.assert_array_equal(np.stack(v, axis=-1), ref[k][ix])
    sparse = calculate(*early)
    frame = effects(sparse, dense)
    print(frame.round(5).to_string(index=False))
    folder = Path("pilot" if pilot else "year")
    folder.mkdir(mode=0o700)
    frame.to_csv(folder / "shifts.csv", index=False, mode="x")
    fields = dict(ids=ids, ending=ends[ix], **{k: np.stack(v, axis=-1) for k, v in sparse.items()})
    if not pilot:
        with np.load("pilot/sparse.npz") as ref:
            for key, v in fields.items():
                np.testing.assert_array_equal(ref[key], v if key == "ids" else v[check])
        print("both sparse days reproduced")
        ci = changes(obs, sparse, e, n, rows[ix], year)
        ci.to_csv(folder / "changes.csv", index=False, mode="x")
    save(folder / "sparse.npz", **fields)
    report(obs, tpi, sparse, {"all_hours": np.ones(len(ix), bool)}, folder)


if __name__ == "__main__":
    if sys.argv[2] not in ("pilot", "year"):
        raise ValueError("expected pilot or year")
    run(Path(sys.argv[1]), sys.argv[2] == "pilot")
