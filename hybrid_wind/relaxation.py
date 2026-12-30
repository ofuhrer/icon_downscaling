"""Development-only sensitivity of the 10 m GP increment before projection."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .daily import sealed
from .dense_score import speed_metrics
from .produce import digest
from .stage_score import align, crossings


def supported(background, gp, surface):
    """Ease at most a third of a downward increment corroborated by surface REA-L."""
    gap = background - gp
    agree = np.divide(surface - gp, gap, out=np.zeros_like(gap, float), where=gap > 0)
    return 0.75 - 0.25 * np.clip(agree, 0, 1)


def rescale(initial, adjusted, fraction):
    # At each endpoint the horizontal update is parallel to the incoming
    # velocity and never reverses it for weights in [0, 1]. Endpoint
    # speed and components therefore average linearly in the fraction.
    f = np.asarray(fraction)
    if not ((f >= 0) & (f <= 1)).all():
        raise ValueError("invalid fraction")
    trial = initial + (adjusted - initial) * (f[..., None] / 0.75)
    if not (np.hypot(trial[..., 1], trial[..., 2]) <= trial[..., 0] + 1e-9).all():
        raise ValueError("unphysical average")
    return trial


def run(root):
    folder = root / "stages-6034400"
    path = sealed(folder, "sample")
    if digest(path) != "bca04020fd3414b12e179236f31f074e756855e757829357762e882b8868e9fd":
        raise ValueError("expected original development trace")
    rows = []
    for day, ref, sha in [
        (
            "storm",
            "febdaily-fe5b925",
            "b9d220abb47488ad1f2cc1a80badb4a980b5a1b6e09cdb3ec051ea5a6ba4ebd2",
        ),
        (
            "summer",
            "juldaily-be8b520",
            "09f8dfd32de058c862fa8921fc38d173619877613a99c4cea7877c778b9f7bc9",
        ),
    ]:
        paired = root / ref / "paired.npz"
        if digest(paired) != sha:
            raise ValueError("wrong development reference")
        with np.load(path) as s, np.load(paired) as d:
            stages = align(s, d)
            a, b = stages["initial"], stages["adjusted"]
            fraction = supported(a[..., 0], d["gp"], d["rea"])
            for method, weight in [
                ("original", 0.75),
                ("half", 0.50),
                ("full", 1.0),
                ("supported", fraction),
            ]:
                speed, x, z = np.moveaxis(rescale(a, b, weight), -1, 0)
                _, u, v = np.moveaxis(d["measured"], -1, 0)
                mask = np.isfinite(u + v)
                for group, keep in [
                    ("all", np.ones(len(d["ids"]), bool)),
                    ("high", d["tpi"] > 50),
                    ("valley", d["tpi"] < -50),
                ]:
                    y, pred = d["obs"][:, keep], speed[:, keep]
                    strong = y > 8
                    good = mask & keep
                    rows.append(
                        dict(
                            day=day,
                            group=group,
                            method=method,
                            **speed_metrics(y, pred),
                            **crossings(y, b[:, keep, 0], pred),
                            strong_mae=np.mean(abs(pred[strong] - y[strong]))
                            if strong.any()
                            else np.nan,
                            vector_mae=np.hypot(x - u, z - v)[good].mean()
                            if good.any()
                            else np.nan,
                        )
                    )
    frame = pd.DataFrame(rows)
    frame.to_csv("sensitivity.csv", index=False, mode="x")
    print(
        frame[["day", "group", "method", "mae", "strong_mae", "vector_mae", "hits", "false", "csi"]]
        .round(4)
        .to_string(index=False)
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]))
