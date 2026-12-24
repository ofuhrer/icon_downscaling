"""Reproduce the terrain, scale and observation checks from field_compare output."""

from itertools import combinations
from pathlib import Path
import sys

import numpy as np
import pandas as pd


def compare(out):
    a = np.load(out / "paired.npz")
    z = a["tpi"]
    names = [str(k) for k in a["names"] if k not in ("H200", "O200")]
    terrain, timing = [], []
    arrays = {k: a[k] for k in names}
    for day, sl in [(0, slice(None)), (2, slice(0, 9)), (3, slice(9, None))]:
        means = {}
        for k, b in arrays.items():
            field = b[sl]
            means[k] = field.mean((1, 2))
            for level in (50, 100, 150, 200):
                low, high = field[:, z <= -level].mean(1), field[:, z >= level].mean(1)
                terrain.append(
                    dict(
                        day=day,
                        run=k,
                        threshold=level,
                        low=low.mean(),
                        high=high.mean(),
                        high_minus_low=(high - low).mean(),
                        higher_faster=(high > low).sum(),
                        n=len(low),
                    )
                )
        for k, other in combinations(names, 2):
            x, y = arrays[k][sl], arrays[other][sl]
            xa, ya = x - x.mean(0), y - y.mean(0)
            r = (xa * ya).mean(0) / (x.std(0) * y.std(0))
            timing.append(
                dict(
                    day=day,
                    run1=k,
                    run2=other,
                    temporal=np.corrcoef(means[k], means[other])[0, 1],
                    cell_median=np.nanmedian(r),
                    pattern=np.corrcoef(x.mean(0).ravel(), y.mean(0).ravel())[0, 1],
                    departures=np.corrcoef(xa.ravel(), ya.ravel())[0, 1],
                )
            )
    pd.DataFrame(terrain).to_csv(out / "terrain.csv", index=False)
    pd.DataFrame(timing).to_csv(out / "timing.csv", index=False)

    rows = []
    s = pd.read_csv(out / "stations.csv")
    for dx in (1000, 500, 250, 100):
        for site, g in s.groupby("site"):
            p = g.pivot(index=["day", "end"], columns="run", values="ae")
            for day, sample in [(0, p), (2, p.loc[2]), (3, p.loc[3])]:
                on, off = sample[f"C{dx}"], sample[f"O{dx}"]
                change = off - on
                omit = (change.sum() - change) / (len(change) - 1)
                rows.append(
                    dict(
                        dx=dx,
                        site=site,
                        day=day,
                        n=len(on),
                        on=on.mean(),
                        off=off.mean(),
                        change=change.mean(),
                        off_wins=(change < 0).sum(),
                        omit_min=omit.min(),
                        omit_max=omit.max(),
                    )
                )
    pd.DataFrame(rows).to_csv(out / "paired_errors.csv", index=False)


if __name__ == "__main__":
    compare(Path(sys.argv[1]))
