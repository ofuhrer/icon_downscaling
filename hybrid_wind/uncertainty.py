"""Evaluate coverage of the GP speed intervals before the diagnostic adjustment."""

from pathlib import Path
import sys

import numpy as np
from .portable import Frozen
from .variance import intervals
from .sensitivity import interval


def check(root, model, year, pilot):
    gp = Frozen(model)
    with (
        np.load(root / "annual-target.npz") as t,
        np.load(root / "annual-context.npz") as c,
        np.load(year) as v,
        np.load(pilot) as p,
    ):
        swiss = (t["smn"] | t["spn"]).astype(bool)
        np.testing.assert_array_equal(t["ids"], c["ids"])
        np.testing.assert_array_equal(t["ids"][swiss], v["ids"])
        np.testing.assert_array_equal(v["hours"], t["t"])
        np.testing.assert_array_equal(v["ids"], p["ids"])
        for key in ("observed", "replay"):
            np.testing.assert_allclose(v[key][p["hours"] - 1], p[key], atol=1e-8, rtol=0)
        y = t["obs"][:, swiss]
        tpi = c["TOPO_TPI_2000M"][0, -len(swiss) :][swiss]
        valid = np.isfinite(y)
        if valid.sum() != 403919 or y.shape != (8784, 48):
            raise ValueError("verification support")
        speed, mu, sd = v["observed"].transpose(1, 0, 2)
        ref = v["replay"][:, 0]
        lo, hi = intervals(gp, mu, sd)
        covered = (lo <= y) & (y <= hi)
        for name, sites in [
            ("all", np.ones(48, bool)),
            ("exposed", tpi > 50),
            ("valley", tpi < -50),
        ]:
            good = valid[:, sites]
            hits = covered[:, sites]
            rates = (hits & good).sum(0) / good.sum(0)
            print(
                name,
                len(rates),
                "site average coverage, interval, site min-max",
                rates.mean(),
                interval(hits, good),
                rates.min(),
                rates.max(),
            )
        rates = (covered & valid).sum(0) / valid.sum(0)
        for i in np.argsort(rates)[:5]:
            sel = valid[:, i]
            print(
                "lowest",
                v["ids"][i],
                "TPI reports coverage low high misses bias",
                tpi[i],
                sel.sum(),
                rates[i],
                (y[sel, i] < lo[sel, i]).mean(),
                (y[sel, i] > hi[sel, i]).mean(),
                (speed[sel, i] - y[sel, i]).mean(),
            )
        delta = abs(speed - y) - abs(ref - y)
        print(
            "equal-site MAE, change and paired interval",
            np.nanmean(abs(speed - y), 0).mean(),
            np.nanmean(delta, 0).mean(),
            interval(delta, valid),
        )
        print("annual mean change range", (speed - ref).mean(0).min(), (speed - ref).mean(0).max())
        print("annual mean MAE matched support", abs(np.nanmean(speed - y, 0)).mean())
        for label, x in [("reporting", speed), ("replay", ref)]:
            high = x > 8
            event = y > 8
            print(label, "CSI", ((event & high) & valid).sum() / ((event | high) & valid).sum())


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
