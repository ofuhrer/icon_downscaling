import unittest
import numpy as np

from surfaces import indexer, weights, hourly, sampler


class SurfaceTest(unittest.TestCase):
    def test_overlap(self):
        idx = indexer(0, 0, 200, 5)
        ids, w = weights(idx, 0, 0, 100)
        np.testing.assert_array_equal(ids, [0, 1, 5, 6])
        np.testing.assert_allclose(w, [0.64, 0.16, 0.16, 0.04])
        full = indexer(2778000, 1190000, 250, 16)
        a = np.arange(256)
        np.testing.assert_array_equal(sampler(full, "native")(a), sampler(full, 20)(a))

    def test_mean_speed(self):
        t = np.arange(-12, 13) * 300
        u = np.sign(t)[:, None, None]
        d = hourly(dict(time=t, u10=u, v10=u * 0))
        self.assertEqual(list(d), [0, 1])
        np.testing.assert_allclose(d[1], 23 / 24)
