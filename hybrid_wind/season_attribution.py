"""Account for point-to-grid speed changes, separating GP, weather and statistical increments."""

import hashlib
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_events import PREDICTIONS
from .daily import sealed
from .produce import digest
from .season_budget import SAMPLE, expand, groups, read
from .season_sample import WAVES
from .season_sampling import daily
from .verification_plan import annual_sets

EXTRACTS = "e76d7dae7e33ba215565e6c39ba9dc11e888aacabe89e8ba844da0b69df836f0"


def contributions(point, parent, cell, tree_point, tree_cell, adjusted, projected):
    if any(
        v.shape != point.shape or not np.isfinite(v).all()
        for v in (point, parent, cell, tree_point, tree_cell, adjusted, projected)
    ):
        raise ValueError("misaligned or nonfinite predictions")
    terms = dict(
        parent_minus_point=parent - point,
        interpolation=cell - parent,
        statistical_increment=(tree_cell - cell) - (tree_point - point),
        column=adjusted - tree_cell,
        projection=projected - adjusted,
    )
    np.testing.assert_allclose(sum(terms.values()), projected - tree_point, rtol=0, atol=1e-10)
    terms.update(gp=cell - point, transfer=tree_cell - tree_point, net=projected - tree_point)
    return terms


def run(h):
    sample = read(h / "season-comparison-c2ac122/both/sample.npz", SAMPLE)
    annual = read(h / "corridor-transfer-8893511/predictions-2019.npz", PREDICTIONS[2019])
    days = sorted(WAVES[0] + WAVES[1])
    files = [sealed(h / "season-results", day) for day in days]
    if hashlib.sha256("".join(map(digest, files)).encode()).hexdigest() != EXTRACTS:
        raise ValueError("wrong station extracts")
    parent, cell = [], []
    for i, f in enumerate(files):
        sl = slice(i * 24, (i + 1) * 24)
        with np.load(f) as a:
            np.testing.assert_array_equal(a["ids"], sample["ids"])
            np.testing.assert_array_equal(a["ending_utc"], sample["ending"][sl])
            np.testing.assert_array_equal(a["targets"][:, 1], sample["directional_cell"][sl])
            parent.append(a["gp"])
            cell.append(a["targets"][:, 0])
    np.testing.assert_array_equal(annual["ids"], sample["ids"])
    ends = annual["ending"]
    valid = np.isfinite(annual["obs"])
    ix = np.searchsorted(ends, sample["ending"])
    np.testing.assert_array_equal(ends[ix], sample["ending"])
    np.testing.assert_array_equal(annual["obs"][ix], sample["obs"])
    np.testing.assert_array_equal(annual["directional"][ix], sample["directional_point"])
    terms = contributions(
        *(
            v.astype(float)
            for v in (
                annual["gp"][ix],
                np.concatenate(parent),
                np.concatenate(cell),
                sample["directional_point"],
                sample["directional_cell"],
                sample["adjusted"][..., 0],
                sample["projected"][..., 0],
            )
        )
    )
    months = (ends - np.timedelta64(1, "h")).astype("datetime64[M]")
    chosen, count = np.unique(months[ix[::24]], return_counts=True)
    np.testing.assert_array_equal(count, [2] * 4)
    days_per_month = np.array([(months[::24] == m).sum() for m in chosen])
    complete = annual_sets(ends, valid)[1]
    if complete.sum() != 31 or days_per_month.sum() != 120:
        raise ValueError("changed population")
    rows = []
    for label, keep, n in [
        ("eight_days", np.ones_like(complete), valid[ix].sum(0)),
        ("four_months", complete, valid[np.isin(months, chosen)].sum(0)),
    ]:
        if not n[keep].all():
            raise ValueError("empty reporting site")
        for name, group in {
            **groups(annual["tpi"]),
            **{k: annual["ids"] == k for k in annual["ids"]},
        }.items():
            m = group & keep
            if not m.any():
                continue
            row = dict(period=label, group=name, sites=m.sum(), reports=n[m].sum())
            for term, x in terms.items():
                blocks = (daily(np.where(valid[ix], x, 0))[:, m] / n[m]).mean(1)
                if label == "eight_days":
                    row[term] = blocks.sum()
                else:
                    row[term], row[term + "_se"] = expand(blocks, days_per_month)
            rows.append(row)
    pd.DataFrame(rows).to_csv("attribution.csv", index=False)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
