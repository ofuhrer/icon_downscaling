"""Diagnose first-level wind changes on the cells supporting the observed transect."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

import beam
from gates import BINS, select
import valley_report as valley


def ground(dest, folder, on, off):
    g = pd.read_csv("../gates.csv.gz")
    events = pd.read_csv(dest / "Profiles.csv").event
    g = g[g["mode"].eq("RHE") & g.valid & g.accepted & g.event.isin(events)]
    with np.load(folder / f"core-{on}.npz") as core:
        x, y, _ = beam.coordinates(g, str(core["crs"]))
    with np.load("native.npz") as d:
        r = valley.relief(d["terrain"])[valley.INNER]
        axis = d["axis"][38:123]
    with np.load(folder / f"run-{on}.npz") as a, np.load(folder / f"run-{off}.npz") as b:
        change = b["uv"] - a["uv"]
    assert change.shape == (42, 4, 2, len(axis), len(axis))
    rows = []
    for offset in BINS:
        m = select(g, "RHE", offset)
        i, _ = beam.brackets(axis, x[m])
        j, _ = beam.brackets(axis, y[m])
        cells = [np.column_stack((i + h, j + k)) for h in range(2) for k in range(2)]
        i, j = np.unique(np.vstack(cells), axis=0).T
        row = dict(
            offset_toward_NW_m=offset,
            cells=len(i),
            min_relief=r[j, i].min(),
            max_relief=r[j, i].max(),
            median_clearance=(g.z - g.terrain)[m].median(),
        )
        for q, name in enumerate(["base", "shelter", "thermal", "projected"]):
            arr = valley.speed(change[:, q][:, :, j, i])
            row[name + "_max"] = arr.max()
            row[name + "_mean"] = arr.mean()
        rows.append(row)
    pd.DataFrame(rows).to_csv(dest / "Ridge-ground.csv", index=False, float_format="%.7f")


if __name__ == "__main__":
    ground(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:])
