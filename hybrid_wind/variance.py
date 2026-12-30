"""Isolate the effect of missing-station handling on speed and predictive intervals."""

from pathlib import Path
import sys

import numpy as np

from .portable import Frozen
from .replay import save


def compare(gp, x, y, ref):
    # The mean solve is identical. Compute the variance with reporting sites only.
    n = len(y)
    out = gp.predict(gp.condition(x[:n], y, "observed"), x[n:])
    if abs(out[1] - ref).max() > 1e-3:
        raise ValueError("latent mean mismatch")
    return np.array(out)


def replay(gp, source, prefix, rows, swiss):
    with (
        np.load(source / (prefix + "-context.npz")) as c,
        np.load(source / (prefix + "-prod.npz")) as ref,
    ):
        np.testing.assert_array_equal(c["t"], ref["t"])
        np.testing.assert_array_equal(c["ids"], ref["ids"])
        n = len(c["context"])
        if set(c["ids"]) & set(c["context"]) or n != 685:
            raise ValueError("invalid context")
        size = (len(c["t"]), n + len(c["ids"]))
        cols = np.r_[np.arange(n), n + np.flatnonzero(swiss)]
        mat = np.empty((len(rows), len(cols), len(gp.names)), dtype="f4")
        for j, k in enumerate(gp.names):
            mat[:, :, j] = np.broadcast_to(c[k], size)[np.ix_(rows, cols)]
        y = c["y"][rows]
        old = np.stack([ref[k][rows][:, swiss] for k in ("pred", "mu", "sd")], axis=1)
        obs = np.stack([compare(gp, row, v, prev[1]) for row, v, prev in zip(mat, y, old)])
        delta = obs - old
        print(
            prefix,
            "mean and max changes in speed, mu, sd",
            delta.mean((0, 2)),
            abs(delta).max((0, 2)),
            flush=True,
        )
        if delta[:, 2].min() < -1e-3:
            raise ValueError("decrease of observed-only variance")
        return obs, old


def intervals(gp, mu, sd):
    q = 1.6448536269514722
    return [gp.a / (gp.c + np.exp(-gp.b * (mu + s * q * sd))) for s in (-1, 1)]


def score(gp, values, y, tpi):
    speed, mu, sd = values.transpose(1, 0, 2)
    lo, hi = intervals(gp, mu, sd)
    for group, mask in [
        ("all", np.ones_like(tpi, dtype=bool)),
        ("ridge", tpi > 50),
        ("valley", tpi < -50),
    ]:
        sel = np.isfinite(y) & mask
        print(
            group,
            "n, MAE, 90% coverage/width, low/high misses",
            sel.sum(),
            abs(speed - y)[sel].mean(),
            ((y >= lo) & (y <= hi))[sel].mean(),
            (hi - lo)[sel].mean(),
            (y < lo)[sel].mean(),
            (y > hi)[sel].mean(),
        )


def run(root, model, mode):
    gp = Frozen(model)
    src = root / "sek2020"
    with np.load(src / "annual-target.npz") as a:
        swiss = (a["smn"] | a["spn"]).astype(bool)
        ids = a["ids"][swiss]
        if mode == "seasonal":
            source = root / "hybrid/boundary-f259134/run672"
            alt, baseline = [
                replay(gp, source, key, np.arange(672), swiss) for key in ("archive", "common")
            ]
            for label, x, z in zip(("observed", "replay"), alt, baseline):
                d = x[:, 0] - z[:, 0]
                print(
                    label,
                    "mean absolute delta, P95, max",
                    abs(d).mean(),
                    np.percentile(abs(d), 95),
                    abs(d).max(),
                )
                for week in d.reshape(4, 168, 48):
                    print("week", abs(week).mean(), week.mean(0).min(), week.mean(0).max())
                save(Path(label + ".npz"), archive=x, common=z, ids=ids)
            return
        rows = {"pilot": np.arange(984, 1008), "year": np.arange(8784)}[mode]
        obs = a["obs"][rows][:, swiss]
        with np.load(src / "annual-context.npz") as c:
            np.testing.assert_array_equal(a["ids"], c["ids"])
            np.testing.assert_array_equal(a["t"], c["t"])
            tpi = c["TOPO_TPI_2000M"][0, 685:][swiss]
        new, old = replay(gp, src, "annual", rows, swiss)
        for label, v in [("replay", old), ("observed", new)]:
            print(label)
            score(gp, v, obs, tpi)
        save(Path(mode + ".npz"), ids=ids, observed=new, replay=old, hours=rows + 1)


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
