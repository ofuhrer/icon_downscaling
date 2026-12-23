import unittest

import pandas as pd

from summit import HOURS, score


class HourTest(unittest.TestCase):
    def test_direction_uses_distinct_hours(self):
        f = pd.DataFrame(
            dict(
                hour=HOURS,
                obs=0,
                dx=200,
                distance=10,
                dz=6,
                hicar=HOURS,
                ml_withheld=HOURS + 1,
                ml_full=1,
            )
        )
        events = pd.DataFrame(dict(sign=[-1, -1, -1, 1, 1], hour=[14, 14, 16, 35, 37]))
        out = score(f, events)
        h = out[out.model == "hicar"].set_index("period")
        self.assertEqual(h.loc["SE shift 0", "mae"], 15)
        self.assertEqual(h.loc["NW shift -1", "mae"], 35)
        self.assertEqual(h.loc["both", "better_than_withheld"], 18)
        self.assertEqual(h.loc["SE shift 0", "omit_min"], 14)
