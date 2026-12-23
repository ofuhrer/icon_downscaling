import unittest

import pandas as pd

from event_skill import summarize
from verify import metrics


class SkillTest(unittest.TestCase):
    def test_gain(self):
        rows = []
        for time, err in [("11:10", 1), ("11:40", 3), ("12:10", 8)]:
            for name, diff in [("obs", 0), ("coarse", err), ("fine", 0.5)]:
                shape = metrics([0, 0, 1, 2, 1, 0, 0])
                if name == "fine":
                    shape["edge_peak"] = True
                rows.append(
                    dict(
                        event="2022-05-03 " + time,
                        mode="RHE",
                        test="primary",
                        flow="NW",
                        shift=0,
                        run=name,
                        mae=diff,
                        **shape,
                    )
                )
        d = summarize(pd.DataFrame(rows), "coarse").set_index("run")
        self.assertEqual(d.loc["fine", "mae_gain"], 3.5)
        self.assertEqual(d.loc["fine", "mae_gain_low"], 1.5)
        self.assertEqual(d.loc["fine", "mae_gain_high"], 7.5)
        self.assertEqual(d.loc["fine", "peak_m_gain_count"], 0)
        self.assertEqual(d.loc["fine", "width_m_gain_count"], 3)
