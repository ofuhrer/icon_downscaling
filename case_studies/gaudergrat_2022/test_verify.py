import unittest
import numpy as np
import pandas as pd

from verify import metrics, evaluate, BINS
from contrasts import contrast


class ScoreTest(unittest.TestCase):
    def test_omit_hour(self):
        rows = []
        for time, value in [("13:09", 1), ("13:39", 2), ("14:09", 6), ("15:09", 20)]:
            for x in BINS:
                if time != "15:09" or x != 90:
                    rows.append(
                        dict(
                            event="2022-05-02 " + time, offset_m=x, a=value if x == 270 else 0, b=0
                        )
                    )
        stats = contrast(pd.DataFrame(rows), "a", "b")
        self.assertEqual(stats["scans"], 3)
        self.assertEqual(stats["deficit"], -3)
        self.assertEqual(stats["omit_hour_min"], -6)
        self.assertEqual(stats["omit_hour_max"], -1.5)

    def test_width(self):
        p = metrics([0.0, 0.0, 1.0, 2.0, 1.0, 0.0, 0.0])
        self.assertEqual(p["width_m"], 180)
        self.assertTrue(np.isnan(metrics([1, 1, 1, 1, 1, 1, 1])["width_m"]))
        self.assertTrue(np.isnan(metrics([0, 1, 2, 2, 2, 2, 2])["width_m"]))
        self.assertTrue(metrics([1, 1, 1, 1, 0, -0.3, -0.4])["reversal"])
        self.assertFalse(metrics([1, 1, 1, 1, 0, -0.3, -0.1])["reversal"])

    def test_complete(self):
        a = pd.DataFrame(
            dict(
                mode="RHE",
                shift=0,
                test="primary",
                flow="NW",
                event="a",
                offset_m=BINS,
                obs=[0, 0, 1, 2, 1, 0, 0],
                model=[1, 1, 2, 3, 2, 1, 1],
            )
        )
        b = a.iloc[:6].assign(event="b", model=-8)
        per, scores = evaluate(pd.concat([a, b], ignore_index=True), ["model"])
        self.assertEqual(len(per), 2)
        self.assertEqual(scores.mae.iloc[0], 1)
        self.assertEqual(scores.events.iloc[0], 1)
        self.assertEqual(scores.mean_width_m.iloc[0], 180)


if __name__ == "__main__":
    unittest.main()
