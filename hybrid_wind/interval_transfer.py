"""Can the native GP interval simply follow the hybrid mean speed increment?"""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .operational import locate
from .portable import Frozen
from .variance import intervals

CASES = {
    313: ("withhold-97fcc84", "lv95-6033247"),
    986: ("withhold-166ea2d-986", "block-6033250"),
    4718: ("withhold-166ea2d-4718", "block-6033265"),
}


def evaluate(y, lo, hi):
    if not np.isfinite(y + lo + hi).all() or np.any(hi < lo) or np.any(lo < 0):
        raise ValueError("invalid interval or observation")
    width = hi - lo
    outside = np.maximum(lo - y, 0) + np.maximum(y - hi, 0)
    return dict(
        count=len(y),
        coverage=(outside == 0).mean(),
        width=width.mean(),
        score=(width + 20 * outside).mean(),
        low=(y < lo).sum(),
        high=(y > hi).sum(),
    )


def run(root, model):
    src = root / "sek2020"
    gp = Frozen(model)
    c = np.load(src / "annual-context.npz")
    a = np.load(src / "annual-target.npz")
    geo = np.load(src / "grid.npz")
    np.testing.assert_array_equal(a["ids"], c["ids"])
    np.testing.assert_array_equal(a["ids"], geo["sites"])
    if set(c["context"]) & set(c["ids"]):
        raise ValueError("target leakage")
    n = len(c["context"])
    times = np.array(list(CASES)) - 1
    features = {}
    for k in gp.names:
        v = c[k]
        features[k] = np.broadcast_to(v, (len(c["t"]), n + len(c["ids"])))[times, :n]
    out = []
    for j, (hour, (source, table)) in enumerate(CASES.items()):
        g = np.load(root / "hybrid" / source / "grid.npz")
        df = pd.read_csv(root / "hybrid" / table / "stations.csv")
        i = hour - 1
        if not g["hour"] == a["t"][i] == c["t"][i] == hour:
            raise ValueError("time mismatch")
        keep = (a["smn"] | a["spn"]).astype(bool) & np.isfinite(a["obs"][i])
        np.testing.assert_array_equal(df.site, a["ids"][keep])
        obs = a["obs"][i, keep]
        np.testing.assert_allclose(df.obs, obs, rtol=1e-6)
        ix, iy = [locate(g[k], geo["s" + k][keep])[0] for k in ("x", "y")]
        context = np.stack([features[k][j] for k in gp.names], axis=1)
        cells = []
        for k in gp.names:
            if k.startswith(("WRI_", "TIME_")):
                cells.append(np.full(len(ix), features[k][j, 0]))
            else:
                arr = g[k]
                step = 4 if arr.shape == (265, 370) else 1
                cells.append(arr[iy // step, ix // step])
        baseline, mu, sd = gp.predict(gp.condition(context, c["y"][i]), np.stack(cells, axis=1))
        np.testing.assert_allclose(df.native_gp, baseline, rtol=0, atol=0.001)
        lower, upper = intervals(gp, mu, sd)
        hy = df["lv95_hybrid" if "lv95_hybrid" in df else "hybrid"].to_numpy()
        for label, center, scale in [
            ("native", baseline, 1),
            ("shift", hy, 1),
            ("shrink", hy, 0.75),
        ]:
            lo = np.maximum(0, center + scale * (lower - baseline))
            hi = center + scale * (upper - baseline)
            for group, mask in [
                ("all", np.ones(len(obs), bool)),
                ("high", df.tpi > 50),
                ("low", df.tpi < -50),
            ]:
                out.append(
                    dict(
                        hour=hour,
                        method=label,
                        group=group,
                        **evaluate(obs[mask], lo[mask], hi[mask]),
                    )
                )
    summary = pd.DataFrame(out)
    print(summary[summary.group == "all"].round(4).to_string(index=False))
    summary.to_csv("intervals.csv", index=False, mode="x")


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
