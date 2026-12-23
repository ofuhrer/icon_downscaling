import unittest
import pandas as pd
import numpy as np
from mast_context import EPOCH, ORIGIN, direction, observed, model


class ContextTest(unittest.TestCase):
    def test_halfhour_and_flow(self):
        bearing = direction(ORIGIN)
        self.assertTrue(301 < bearing < 302)
        times = [EPOCH + pd.Timedelta(minutes=m) for m in [30, 90]]
        obs = pd.DataFrame(
            dict(VW_30MIN_MEAN=[1.0, 2.0], DW_30MIN_MEAN=[bearing, bearing - 180], HS=[100, 99]),
            index=times,
        )
        events = pd.DataFrame(dict(rhe_clock=["2022-05-02 01:09:00"], sign=[1]))
        out = observed(events, obs, ORIGIN, "PAR2")
        np.testing.assert_allclose(out.axis_component, [2, -1])
        self.assertEqual(list(out.supports_upper), [True, False])
        t = np.arange(19) * 300
        d = dict(
            station=np.array(["s"]),
            crs="EPSG:2056",
            sx=[ORIGIN[0]],
            sy=[ORIGIN[1]],
            time=t,
            mast_u=t[:, None] * 0,
            mast_v=t[:, None] * 2,
        )
        np.testing.assert_allclose(model(d, out, "s", "sim").sim, [4500, 900], atol=1e-6)
