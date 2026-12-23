import unittest
import numpy as np
import pandas as pd

from verify import metrics, evaluate, BINS


class ScoreTest(unittest.TestCase):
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
