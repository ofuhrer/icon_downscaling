"""Portable shallow residual trees for a 250 m trial. No pickles or fitting on the cluster."""

from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
import sys
import numpy as np
from numba import njit

from .produce import digest
from .replay import save


def pack(model):
    trees = np.zeros((48, 13, 6))
    if len(model._predictors) != len(trees) or model.n_features_in_ != 11:
        raise ValueError("unexpected fitted model")
    for out, (tree,) in zip(trees, model._predictors, strict=True):
        nodes = tree.nodes
        if nodes["is_categorical"].any() or len(nodes) > len(out):
            raise ValueError("unexpected tree")
        for j, key in enumerate(
            ("feature_idx", "num_threshold", "left", "right", "is_leaf", "value")
        ):
            out[: len(nodes), j] = nodes[key]
    return np.array([model._baseline_prediction.item()]), trees


@njit(boundscheck=True, nogil=True)
def apply(offset, trees, x):
    out = np.empty(len(x), dtype=np.float64)
    for i in range(len(x)):
        z = offset[0]
        for tree in trees:
            node = 0
            for level in range(7):
                row = tree[node]
                if row[4] == 1:
                    z += row[5]
                    break
                node = int(row[2]) if x[i, int(row[0])] <= row[1] else int(row[3])
            else:
                raise ValueError("bad tree depth")
        out[i] = max(0.0, x[i, 0] + z)
    return out


def evaluate(model, x, *, workers=1):
    offset, trees = model
    if (
        offset.shape != (1,)
        or trees.shape != (48, 13, 6)
        or x.shape[-1] != 11
        or not all(np.isfinite(v).all() for v in (offset, trees, x))
    ):
        raise ValueError("invalid portable inputs")
    values = np.ascontiguousarray(x, dtype="f4").reshape(-1, 11)
    if workers == 1:
        return apply(offset, trees, values).reshape(x.shape[:-1])
    # Independent rows keep the fitted order of all 48 additions per cell.
    with ThreadPoolExecutor(max_workers=workers) as pool:
        parts = pool.map(partial(apply, offset, trees), np.array_split(values, workers))
        return np.concatenate(list(parts)).reshape(x.shape[:-1])


def export(h):
    from .corridor import fit
    from .corridor_score import setup, transfer
    from .conditional import HOUR, blocks
    from .corridor_buffer import ORIGINAL

    gp, ids, when, x, y, test, geo = setup(h)
    data = dict(ids=ids)

    def make(key, train):
        offset, trees = pack(fit(x, y, train)["directional"])
        data[key + "_offset"] = offset
        data[key + "_trees"] = trees
        return offset, trees

    file = h / "corridor-development-8893511/predictions-2020.npz"
    if digest(file) != "3b1e9cfe9cd695e4e82938d98ba5bbedbfe492c2050212b52bc08c9f963f929f":
        raise ValueError("wrong development reference")
    with np.load(file) as f:
        np.testing.assert_array_equal(f["ending"], when)
        np.testing.assert_array_equal(f["ids"], ids)
        for i, (train, hold) in enumerate(blocks(when), 1):
            m = make(f"q{i}", train)
            np.testing.assert_array_equal(evaluate(m, test[hold]), f["directional"][hold])
    m = make(
        "table",
        (when - HOUR >= np.datetime64("2020-01-08"))
        & (when - HOUR < np.datetime64("2020-12-31T22")),
    )
    for yr, sha in ORIGINAL.items():
        file = h / f"corridor-transfer-8893511/predictions-{yr}.npz"
        if digest(file) != sha:
            raise ValueError("wrong annual reference")
        t, z, _ = transfer(h, yr, ids, geo, gp)
        with np.load(file) as f:
            np.testing.assert_array_equal(f["ids"], ids)
            np.testing.assert_array_equal(f["ending"], t)
            np.testing.assert_array_equal(evaluate(m, z), f["directional"])
    path = Path("trees.npz")
    save(path, **data)
    print("matched all three point years", digest(path))


if __name__ == "__main__":
    export(Path(sys.argv[1]))
