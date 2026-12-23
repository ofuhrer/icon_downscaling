"""Monthly, pooled-season and annual indicators on the original Swiss pixels."""

import sys
import numpy as np
from extract import D, publish

PERIODS = ["2020", "DJF", "MAM", "JJA", "SON", *[f"{i:02}" for i in range(1, 13)]]
METRICS = ["mean", "p95", "max", "mean_daily_max", "below12", "in12_90", "in50_90", "above90"]
SEASONS = [[11, 0, 1], [2, 3, 4], [5, 6, 7], [8, 9, 10]]


def stats(v):
    assert v.shape[1] % 24 == 0
    return np.stack(
        [
            v.mean(1, dtype=np.float64),
            np.quantile(v, 0.95, axis=1),
            v.max(1),
            v.reshape(len(v), -1, 24).max(2).mean(1, dtype=np.float64),
            (v < 12 / 3.6).mean(1) * 100,
            ((v >= 12 / 3.6) & (v <= 25)).mean(1) * 100,
            ((v >= 50 / 3.6) & (v <= 25)).mean(1) * 100,
            (v > 25).mean(1) * 100,
        ]
    ).astype("f4")


def run(key, i, test):
    coarse = i == 24

    def read(j):
        p = f"{key}{j:02}"
        assert (D / (p + ".ready")).exists()
        if coarse:
            return np.load(D / (p + ".npz"))["series"].T
        return np.load(D / f"{p}-{i:02}.npy", mmap_mode="r")

    months = [read(j) for j in range(1, 13)]
    n = len(months[0])
    if test:
        n = min(200, n)
    out = np.empty((17, 8, n), dtype="f4")
    for a in range(0, n, 1536):
        z = slice(a, min(a + 1536, n))
        parts = [m[z] for m in months]
        year = np.concatenate(parts, axis=1)
        assert year.shape[1] == 8784
        out[0, :, z] = stats(year)
        for j, season in enumerate(SEASONS):
            out[j + 1, :, z] = stats(np.concatenate([parts[k] for k in season], axis=1))
        for j, v in enumerate(parts):
            out[j + 5, :, z] = stats(v)
    assert np.isfinite(out).all()
    assert np.allclose(out[:, 4] + out[:, 5] + out[:, 7], 100, atol=1.0e-4)
    assert (out[:, 6] <= out[:, 5]).all()
    assert np.allclose(out[0, 2], out[5:, 2].max(0))
    print(key, i, out.shape, out[0].mean(1), flush=True)
    publish(("check" if test else "") + f"stats{key}{i:02}", ind=out)


if __name__ == "__main__":
    j = int(sys.argv[1])
    run("HMR"[j % 3], j // 3, "test" in sys.argv)
