"""Check projection sign, staggering-independent interpolation, no below-ground fill."""

import unittest
import numpy as np

from beam import sample


class RayTest(unittest.TestCase):
    def test_affine(self):
        y, x = np.mgrid[-1:2, -1:2]
        surface = 100 + x + 2 * y
        z = surface + np.array([10, 30, 60])[:, None, None]
        time = np.array([0, 300, 600])
        wind = 1 + x + 3 * y + 0.1 * z + time[:, None, None, None] / 100
        d = dict(
            axis=np.arange(-1, 2),
            surface=surface,
            z=z,
            time=time,
            u=wind,
            v=-2 * wind,
            w=0.5 * wind,
        )
        x = np.array([0.2, -0.8, 1.0, 0, 0])
        y = np.array([0.1, -0.3, -1.0, 0, 0])
        h = np.array([125.0, 120.0, 159.0, 107.0, 161.0])
        sec = np.array([51, 120, 600, 300, 300])
        unit = np.array([[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0], [1.0, 0, 0], [1.0, 0, 0]])
        out = sample(d, sec, x, y, h, np.full(5, 95.0), unit)
        expected = (1 + x + 3 * y + 0.1 * h + sec / 100) * np.array([1, -2, 0.5, 1, 1])
        np.testing.assert_allclose(out.asl_linear[:3], expected[:3])
        self.assertTrue(np.isnan(out.asl_linear[3:]).all())
        self.assertTrue(np.isfinite(out.agl_linear[3]))
        self.assertTrue(np.isnan(out.agl_linear[2]))
        self.assertAlmostEqual(out.asl_nearest[0], expected[0] - 0.51)
        with self.assertRaises(ValueError):
            sample(d, sec - 100, x, y, h, np.full(5, 95.0), unit)


if __name__ == "__main__":
    unittest.main()
