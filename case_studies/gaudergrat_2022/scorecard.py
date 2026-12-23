"""Join comparable hourly summit and beam errors, with separate resource units."""

import argparse
from pathlib import Path

import pandas as pd


def scorecard(root, costs):
    matched = root / "matched"
    mast = pd.read_csv(root / "stations.csv")
    mast = mast.query("station == 'WFJ' and period == 'windows'")
    assert (mast.n == 18).all() and not mast.training_site.any()
    ml = mast.pivot(index="dx", columns="context", values="mae")
    ml = ml.rename(columns={"full": "wf_full_mae", "withheld": "wf_mae"})
    timing = pd.read_csv(root / "cost.csv").set_index("dx")
    assert set(ml.index) == set(timing.index) == {250, 200, 100, 50}
    assert (timing.hours == 48).all()
    ml["model"] = "MLWind"
    ml["elapsed_s"] = timing.total_s
    ml["work"] = "4 CPU threads, 4 km plus stations, 48 h, both networks"
    summit = pd.read_csv(matched / "summit_scores.csv").query("period == 'both'")
    assert (summit.hours == 18).all()
    h = summit.pivot(index="dx", columns="model", values="mae")
    for k, channel in [("ml_full", "wf_full_mae"), ("ml_withheld", "wf_mae")]:
        assert ((h[k] - ml.loc[h.index, channel]).abs() < 2e-6).all()
    h = h.rename(columns={"hicar": "wf_mae"})[["wf_mae"]]
    h["model"] = "HICAR"
    h["work"] = "GPU nodes, 32 km, 41 h, includes output"
    runs = pd.read_csv(costs).set_index("dx_m")
    assert runs.index.is_unique
    assert (runs.times == 493).all() and (runs.extent_km == 32).all()
    assert (runs.checks == 42).all() and (runs.max_relative_bq <= 2e-5).all()
    assert set(runs.index) == set(h.index)
    h["elapsed_s"] = runs.elapsed_s
    h["node_hours"] = runs.node_hours
    h["gpu_peak_mib_first_node"] = runs.gpu_mib
    h["output_gb"] = runs.output_bytes / 1e9
    h["job"] = runs.job.astype(str)
    h["revision"] = runs.hicar
    scores = pd.read_csv(matched / "scores.csv").query("mode == 'RHE' and test == 'primary'")
    scores["dx"] = scores.run.str[1:].astype(int)
    for flow, scans in [("SE", 12), ("NW", 5)]:
        for shift, suffix in [(0, ""), (-1, "_minus1h")]:
            obs = scores[(scores.flow == flow) & (scores["shift"] == shift)].set_index("dx")
            assert obs.index.is_unique
            assert set(obs.index) == set(h.index) and (obs.events == scans).all()
            h[f"radial_{flow}_mae{suffix}"] = obs.mae
    out = pd.concat([h, ml]).rename_axis("dx_m").reset_index()
    out = out.sort_values(["dx_m", "model"], ascending=[False, True])
    out["wf_hours"] = 18
    return out.rename(columns={c: c.replace("wf_", "wfj_") for c in out if c.startswith("wf_")})


def summit_pairs(folder):
    """Positive values mean the finer grid reduces hourly scalar error."""
    data = pd.read_csv(folder / "matched/summit_hours.csv")
    rows = []
    assert data.groupby("hour").obs.nunique().eq(1).all()
    obs = data.drop_duplicates("hour").set_index("hour").obs
    assert len(obs) == 18
    for model in ("hicar", "ml_withheld", "ml_full"):
        forecasts = data.pivot(index="hour", columns="dx", values=model)
        errors = forecasts.subtract(obs, axis=0).abs()
        assert errors.notna().all().all()
        for coarse in errors:
            for fine in errors:
                if fine >= coarse:
                    continue
                gain = errors[coarse] - errors[fine]
                omit = (gain.sum() - gain) / (len(gain) - 1)
                rows.append(
                    dict(
                        model=model,
                        coarse_m=coarse,
                        fine_m=fine,
                        hours=len(gain),
                        improved=int((gain > 0).sum()),
                        gain=gain.mean(),
                        omit_min=omit.min(),
                        omit_max=omit.max(),
                        may2=gain[gain.index < 24].mean(),
                        may3=gain[gain.index >= 24].mean(),
                    )
                )
    return pd.DataFrame(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("costs", type=Path)
    args = parser.parse_args()
    scorecard(args.folder, args.costs).to_csv(
        args.folder / "scorecard.csv", index=False, float_format="%.6f"
    )
    summit_pairs(args.folder).to_csv(
        args.folder / "matched/summit_pairs.csv", index=False, float_format="%.6f"
    )
