import unittest
import numpy as np
import pandas as pd

from ridge_geometry import coverage


class GeometryTest(unittest.TestCase):
    def test_sign_and_clearance(self):
        core = dict(dx=100, crs="EPSG:2056", axis=np.array([0, 100]))
        for name, level in [("surface", 120), ("lowest", 130), ("highest", 210)]:
            core[name] = np.full((2, 2), level)
        gates = pd.DataFrame(
            dict(
                mode="RHE",
                e=50,
                n=50,
                z=140,
                terrain=[110, 135],
                event=["a", "b"],
                ref=[-2, 2],
                offset=[90, 90],
            )
        )
        se, nw = coverage(core, gates)
        self.assertEqual((se["flow"], se["offset"], se["dz_median"]), ("SE", -90, 10))
        self.assertEqual((nw["flow"], nw["offset"], nw["matched"], nw["shared"]), ("NW", 90, 1, 0))
