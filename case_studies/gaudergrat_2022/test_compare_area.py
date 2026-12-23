import unittest
import numpy as np
from compare_area import overlap, compare


class AreaTest(unittest.TestCase):
    def test_integral(self):
        for dx in [250, 200, 100, 50]:
            x = np.arange(-4000, 4001, dx)
            w = overlap(x, dx, 8000)
            np.testing.assert_allclose(
                w.sum(axis=0) * 250, np.r_[dx / 2, np.full(len(x) - 2, dx), dx / 2]
            )
            self.assertAlmostEqual((w @ x).mean(), 0)
        with self.assertRaises(AssertionError):
            overlap(x[1:], dx, 8000)

    def test_window(self):
        a = dict(crs="same", t=np.arange(43200, 75601, 300))
        a.update({k: np.ones((109, 32, 32)) for k in ("u", "v", "speed")})
        b = dict(a, speed=2 * a["speed"])
        row1, row2 = compare(a, b)
        self.assertEqual(row1["speed_mae"], 1)
        self.assertEqual(row2["vector_mean"], 0)
        self.assertEqual(row2["cells"], 64)
