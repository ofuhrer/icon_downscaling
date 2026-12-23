"""Audit angular coverage and sensitivity to signal screening at the selected crossings."""

import sys

import numpy as np
import pandas as pd

from gates import BINS


def audit(rays, episodes):
    r = rays[
        (rays["mode"] == "RHE")
        & (rays["shift"] == 0)
        & rays.valid
        & rays.event.isin(episodes.rhe_clock)
    ].copy()
    # Coordinates and angles in LV95. Split the frozen 290-310 degree sector.
    r["az"] = np.rad2deg(np.arctan2(r.e - r.e0, r.n - r.n0)) % 360
    result = []
    for event, q in r.groupby("event"):
        sign = int(np.sign(q.ref.iloc[0]))
        for mid in BINS:
            sub = q[(q.offset - mid * sign).abs() < 45]
            for name, v in [
                ("all", sub),
                ("south", sub[sub.az < 300]),
                ("north", sub[sub.az >= 300]),
                ("snr_gt_one", sub[sub.snr > 1]),
            ]:
                w = sign * v.obs
                result.append(
                    dict(
                        event=event,
                        offset_m=mid,
                        subset=name,
                        n=len(v),
                        reversed_count=(w < 0).sum(),
                        obs=w.median(),
                        q10=w.quantile(0.1),
                        q90=w.quantile(0.9),
                        hicar=sign * v.asl_linear.median(),
                        terrain_delta=(v.surface - v.terrain).median(),
                    )
                )
    return pd.DataFrame(result)


if __name__ == "__main__":
    audit(pd.read_csv(sys.argv[1]), pd.read_csv(sys.argv[2])).to_csv(
        sys.argv[3], index=False, float_format="%.5f"
    )
