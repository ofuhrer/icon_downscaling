"""Paired 2020 network sensitivity on the fixed Swiss evaluation set."""

import sys
from pathlib import Path
import numpy as np


def interval(values, valid, replicates=2000):
    """Circular moving blocks of 7 whole days, sampled jointly at all sites."""
    if values.shape != valid.shape or len(values) != 8784:
        raise ValueError("need the full leap year")
    n = 366

    def daily(a):
        return a.reshape(n, 24, -1).sum(axis=1, dtype=float)

    delta = daily(np.where(valid, values, 0))
    support = daily(valid)
    rng = np.random.default_rng(2020)
    starts = rng.integers(0, n, (replicates, 53, 1))
    samples = ((starts + np.arange(7)) % n).reshape(replicates, -1)[:, :n]
    weights = np.stack([np.bincount(s, minlength=n) for s in samples])
    size = weights @ support
    if np.any(size == 0):
        raise ValueError("a resample lost a whole site")
    return np.quantile(((weights @ delta) / size).mean(axis=1), [0.025, 0.975])


def run(source, replay):
    a = np.load(source / "annual-target.npz")
    mask = (a["smn"] | a["spn"]).astype(bool)
    y = a["obs"][:, mask].astype(float)
    valid = np.isfinite(y)
    if mask.sum() != 48 or valid.sum() != 403919:
        raise ValueError("unexpected verification sample")

    def get(p):
        with np.load(p) as f:
            for k in ["t", "ids"]:
                np.testing.assert_array_equal(a[k], f[k])
            return f["pred"][:, mask].astype(float)

    full = get(source / "annual-prod.npz")
    sparse = get(replay / "sparse-prod.npz")
    shift = sparse - full
    for label, delta in [
        ("change in speed", shift),
        ("change in absolute error", abs(sparse - y) - abs(full - y)),
    ]:
        site = np.nanmean(np.where(valid, delta, np.nan), axis=0)
        print(
            label,
            "mean",
            site.mean(),
            "95% temporal interval",
            interval(delta, valid),
            "site range",
            site.min(),
            site.max(),
            "increases",
            int((site > 0).sum()),
        )
    means = shift.mean(axis=0)
    print(
        "unmasked annual shift",
        means.mean(),
        means.min(),
        means.max(),
        "absolute shifts >0.2 m/s",
        int((abs(means) > 0.2).sum()),
    )


if __name__ == "__main__":
    run(*(Path(p) for p in sys.argv[1:]))
