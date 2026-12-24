"""Event-hour omission tests for complete, paired Gaudergrat lidar profiles."""
from pathlib import Path
import sys

import numpy as np
import pandas as pd


def compute(root):
    p = pd.read_csv(root / "profiles.csv")
    times = pd.read_csv(root / "episodes.csv").set_index("rhe_clock").hour
    keys = ["flow", "mode", "shift", "test"]
    rows = []
    for labels, g in p[p["mode"].isin(["RHE", "RHI"])].groupby(keys):
        g = g[g.groupby("event").event.transform("size") == 7]
        if g.empty:
            continue
        names = [k for k in g if k.startswith(("I", "H", "R")) and k[1:].isdigit()]

        def matrix(k):
            return g.pivot(index="event", columns="offset_m", values=k).sort_index(axis=1)

        obs = matrix("obs")
        hours = times.loc[obs.index].to_numpy()
        obs = obs.to_numpy()
        for model in names:
            x = matrix(model).to_numpy()
            assert x.shape == obs.shape and np.isfinite(x+obs).all()
            error = x - obs
            losses = dict(mae=abs(error).mean(axis=1),
                          shape_mae=abs(error - error.mean(axis=1, keepdims=True)).mean(axis=1),
                          sign=(np.sign(x) == np.sign(obs)).mean(axis=1),
                          crest_sign=np.sign(x[:, 3]) == np.sign(obs[:, 3]),
                          drop=x[:, 3] - x[:, -1], drop_error=error[:, 3] - error[:, -1],
                          drop_mae=abs(error[:, 3] - error[:, -1]))
            for baseline in ["H250", "I509", "I255", "R255"]:
                if baseline in names and model != baseline:
                    losses["vs_" + baseline] = losses["mae"] - abs(matrix(baseline).to_numpy() - obs).mean(axis=1)
            for key, v in losses.items():
                omitted = [v[hours != h].mean() for h in np.unique(hours)] if len(set(hours)) > 1 else [np.nan]
                rows.append(dict(zip(keys, labels), model=model, events=len(x), hours=len(set(hours)),
                                 metric=key, mean=v.mean(), low=min(omitted), high=max(omitted)))
    pd.DataFrame(rows).to_csv(root / "robustness.csv", index=False)


if __name__ == "__main__":
    compute(Path(sys.argv[1]))
