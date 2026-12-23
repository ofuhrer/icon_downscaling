"""Test how much of the directional contrast survives event and terrain selection."""

import pandas as pd
import numpy as np
from sample import OUT, SITES, S
from score import labels, scores


def run():
    d = pd.read_pickle("matches.pkl")
    roles = pd.read_csv(OUT / "sites.csv", index_col="id").role
    d = d[d.sector.isin(["windward", "lee"])].copy()
    extra = []
    extra.extend(scores(d[(d.Oc >= 0.2) & (d.Os >= 0.2)], "noncalm"))
    # Match the hourly vector-mean operator of REA-L. MLWind is scalar only.
    obs = pd.read_pickle("obs2020.pkl")
    vectors = d.astype({"Hc": float, "Hs": float})
    for pair, v in d.groupby("pair"):
        for suffix, site in zip("cs", pair.split("-")):
            for k in "OH":
                speed = abs(obs[site][k.lower() + "d"].loc[v.index])
                vectors.loc[vectors.pair == pair, k + suffix] = speed.to_numpy()
    vectors = vectors.dropna(subset=["Oc", "Os"])
    extra.extend(
        row
        for row in scores(vectors, "vector_speed")
        if row["source"] in {"IMIS", "HICAR", "REA-L"}
    )
    # Approximate 10m sensitivity only. No assumed height correction in primary scores.
    scaled = d.copy()
    for q in ["Oc", "Os"]:
        scaled[q] *= (10 / 6.5) ** (1 / 7)
    extra.extend(scores(scaled, "nominal_10m"))
    alt = SITES.Hz - S.elevation
    extra.extend(
        scores(d[(d.ridge.map(alt).abs() <= 100) & (d.flank.map(alt).abs() <= 100)], "within_100m")
    )
    extra.extend(
        scores(d[d.ridge.map(roles).eq("test") & d.flank.map(roles).eq("test")], "test_only")
    )
    extra.extend(scores(d[(d.ref > 5) & (d.coherence > 0.95)], "coherent"))
    extra.extend(scores(d[d.oc > 1], "forward_crest"))
    pd.DataFrame(extra).to_csv(OUT / "sensitivity.csv", index=False, float_format="%.5f")
    # For each pair, break when the sector switches or a gap exceeds three hours.
    d = d.sort_values(["pair", "hour"])
    d["event"] = (
        (d.pair != d.pair.shift()) | (d.sector != d.sector.shift()) | (d.hour.diff() > 3)
    ).cumsum()
    q = d.groupby(["event", "pair", "sector"]).agg(
        {
            "hour": ["min", "max", "size"],
            **{
                k: "mean"
                for k in ["ref", "Oc", "Os", "Hc", "Hs", "Mc", "Ms", "Rc", "Rs", "Bc", "Bs"]
            },
        }
    )
    q.columns = ["start_hour", "end_hour", "n", *q.columns.get_level_values(0)[3:]]
    q = q.reset_index()
    q.to_csv(OUT / "events.csv", index=False, float_format="%.4f")
    ev = []
    rng = np.random.default_rng(2020)
    for sector, v in q[q.n >= 3].groupby("sector"):
        draw = rng.integers(0, len(v), (1500, len(v)))
        for k in "OHMRB":
            gain = (v[k + "c"] - v[k + "s"]).to_numpy()
            lo, hi = np.percentile(gain[draw].mean(1), [2.5, 97.5])
            ev.append(
                dict(
                    role=sector,
                    source=labels[k],
                    events=len(v),
                    pairs=v.pair.nunique(),
                    contrast=gain.mean(),
                    lo=lo,
                    hi=hi,
                )
            )
    pd.DataFrame(ev).to_csv(OUT / "event_scores.csv", index=False, float_format="%.4f")


def balanced():
    d = pd.read_pickle("matches.pkl")
    d = d[d.sector.isin(["lee", "windward"])].copy()
    # Keep a fixed set with at least 50 hours in each direction.
    counts = pd.crosstab(d.pair, d.sector)
    use = counts.index[counts.min(axis=1) >= 50]
    v = (
        d[d.pair.isin(use)]
        .groupby(["sector", "pair"])[[k + j for k in "OHMRB" for j in "cs"]]
        .mean()
    )
    rows = []
    for sector in ["windward", "lee"]:
        w = v.loc[sector]
        for k in "OHMRB":
            flank = w[k + "s"]
            crest = w[k + "c"]
            rows.append(
                dict(
                    sector=sector,
                    pairs=len(w),
                    model=labels[k],
                    crest=crest.mean(),
                    flank=flank.mean(),
                    contrast=(crest - flank).mean(),
                    mean_flank_ratio=(flank / crest).mean(),
                    pair_ids=" ".join(use),
                )
            )
    pd.DataFrame(rows).to_csv(OUT / "balanced.csv", index=False, float_format="%.4f")


if __name__ == "__main__":
    run()
    balanced()
