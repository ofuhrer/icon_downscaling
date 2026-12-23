"""Withhold all SLF and co-located inputs from the frozen MLWind conditioning set."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from predict import predict  # noqa: E402


def prepare(trial=False):
    raw = np.load("../sek2020/annual-context.npz")
    z = pd.read_csv("points.csv").query("offset==0")
    obs = raw["y"]
    ids = np.r_[raw["context"], raw["ids"]]
    coords = np.column_stack([raw["TOPO_EASTING"][0], raw["TOPO_NORTHING"][0]])
    distances = cKDTree(z[["x", "y"]]).query(coords)[0]
    keep = (distances >= 300) & ~np.char.startswith(ids, "SLF") & (np.arange(len(ids)) < 685)
    assert keep.any() and keep.sum() < 685
    order = np.r_[np.flatnonzero(keep), np.flatnonzero(~keep)]
    count = int(keep.sum())
    print("retained", count, "context, withheld", len(ids) - count, flush=True)
    n = 24 if trial else len(obs)
    fields = {
        k: raw[k][:n, order] if raw[k].shape[1] == 768 else raw[k][:n]
        for k in raw.files
        if k not in {"y", "ids", "context", "t"}
    }
    assert not (np.char.startswith(ids[keep], "SLF")).any()
    label = "pilot" if trial else "blind"
    np.savez(
        label + "-context.npz",
        **fields,
        ids=ids[~keep],
        context=ids[keep],
        y=obs[:n, keep[:685]],
        t=raw["t"][:n],
    )
    predict(label, Path("../sek2020/prod"))


if __name__ == "__main__":
    prepare("pilot" in sys.argv)
