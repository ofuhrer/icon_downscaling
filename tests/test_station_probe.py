from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import numpy as np
from hybrid_wind.station_probe import Probe
from hybrid_wind.portable import Frozen


def test_cross_covariance():
    rng = np.random.default_rng(2023)
    gp = Probe.__new__(Probe)
    gp.variance = 2.352
    gp.time = Counter()
    with ThreadPoolExecutor(4) as gp.pool:
        for sites, cells in [(1, 1024), (21, 2560), (119, 47360), (121, 121)]:
            z, x = rng.normal(size=(sites, 7)), rng.normal(size=(cells, 7))
            np.testing.assert_array_equal(gp.covariance(z, x), Frozen.covariance(gp, z, x))


def test_fused_encoder():
    from hybrid_wind.station_encode import encode

    rng = np.random.default_rng(2026)
    gp = Frozen.__new__(Frozen)
    gp.names = list(range(9))
    p = gp.p = dict(
        offset=rng.normal(size=9).astype("f4"),
        scale=rng.uniform(0.01, 1, 9).astype("f4"),
        spatial=np.array([2, 5, 8]),
        spatial_length=np.float32(0.5),
        kernel_length=np.float32(1.3),
    )
    for name, n in (("mean", 1), ("kernel", 4)):
        p[name] = rng.permutation(9)[:6]
        for i, (rows, cols) in enumerate([(11, 6), (7, 11), (n, 7)]):
            p[f"{name}_{i}_weight"] = rng.normal(size=(rows, cols)).astype("f4")
            p[f"{name}_{i}_bias"] = rng.normal(size=rows).astype("f4")
    x = rng.normal(size=(193, 9)).astype("f4")
    original = x.copy()
    for a, b in zip(encode(gp, x), gp.encode(x), strict=True):
        np.testing.assert_array_equal(a, b)
    np.testing.assert_array_equal(original, x)
