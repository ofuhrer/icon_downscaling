"""Observation-relative effects on matched scans, with each clock hour omitted in turn."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd


def omitted(d):
    # A sensitivity range. Repeated scans of one afternoon are not independent.
    hour = pd.to_datetime(d.index).ceil("h")
    if len(hour.unique()) < 2:
        return np.nan, np.nan
    v = [d[hour != h].mean() for h in hour.unique()]
    return min(v), max(v)


def paired(frames, baseline):
    obs = frames["obs"]
    assert baseline in frames and obs.index.is_unique
    for name, f in frames.items():
        if name == "obs":
            continue
        assert obs.index.equals(f.index)
        scored = dict(run=name, n=len(f), hours=pd.to_datetime(f.index).ceil("h").nunique())
        ref = frames[baseline]
        for field in ["mae", "rise", "deficit", "excess", "peak", "peak_m", "recovery", "width_m"]:
            err = f[field] - obs[field]
            control = ref[field] - obs[field]
            if field == "peak_m":
                # Edge maxima are censored. A peak may lie outside the scan.
                valid = ~(f.edge_peak.astype(bool) | obs.edge_peak.astype(bool))
                err = err.where(valid)
                control = control.where(~(ref.edge_peak.astype(bool) | obs.edge_peak.astype(bool)))
            gain = (control.abs() - err.abs()).dropna()
            scored[field + "_count"] = int(err.count())
            scored[field + "_bias"] = err.mean()
            scored[field + "_abs"] = err.abs().mean()
            scored[field + "_gain_count"] = len(gain)
            scored[field + "_gain"] = gain.mean()
            scored[field + "_gain_low"], scored[field + "_gain_high"] = omitted(gain)
        observed = obs.reversal.astype(bool)
        forecast = f.reversal.astype(bool)
        scored.update(
            reversals=int(observed.sum()),
            hits=int((observed & forecast).sum()),
            false_alarms=int((~observed & forecast).sum()),
            edge_obs=int(obs.edge_peak.sum()),
            edge_model=int(f.edge_peak.sum()),
            bounded_obs=int(obs.width_m.count()),
            bounded_model=int(f.width_m.count()),
        )
        yield scored


def summarize(events, baseline):
    results = []
    q = events[(events["mode"] == "RHE") & (events.test != "footprint250")]
    for (flow, shift, test), g in q.groupby(["flow", "shift", "test"]):
        frames = {name: f.set_index("event").sort_index() for name, f in g.groupby("run")}
        for row in paired(frames, baseline):
            results.append(dict(flow=flow, shift=shift, test=test, baseline=baseline, **row))
    return pd.DataFrame(results)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    summarize(pd.read_csv(root / "events.csv"), sys.argv[2]).to_csv(
        root / "event_skill.csv", index=False, float_format="%.6f"
    )
