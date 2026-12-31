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
