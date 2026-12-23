"""Separate observed pairs, speed-matched reversals and gridded ridge profiles."""

import numpy as np
import pandas as pd
from sample import OUT, SITES
from score import labels


def matched(d):
    rows = []
    d = d.assign(speed=np.floor(d.ref))
    # Common support. Within each pair, use the same speed-bin weights on both sides.
    for pair, v in d.groupby("pair"):
        n = pd.crosstab(v.speed, v.sector)
        weights = n.min(axis=1)
        weights = weights[weights >= 10]
        if weights.sum() < 50:
            continue
        for k, source in labels.items():
            row = dict(pair=pair, source=source, matched_weight=weights.sum(), bins=len(weights))
            for role in ["windward", "lee"]:
                b = v[(v.sector == role) & v.speed.isin(weights.index)]
                mean = b.groupby("speed")[[k + "c", k + "s", "ref"]].mean().loc[weights.index]
                crest, slope, ref = np.average(mean, axis=0, weights=weights)
                row.update(
                    {
                        role + "_n": len(b),
                        role + "_ref": ref,
                        role + "_flank": slope,
                        role + "_crest": crest,
                        role + "_ratio": slope / crest,
                    }
                )
            rows.append(row)
    a = pd.DataFrame(rows)
    a.to_csv(OUT / "reversals.csv", index=False, float_format="%.6f")
    rng = np.random.default_rng(2020)
    out = []
    for var in ["ratio", "flank", "crest"]:
        x = a.pivot(index="pair", columns="source", values="windward_" + var)
        y = a.pivot(index="pair", columns="source", values="lee_" + var)
        draws = rng.integers(0, len(x), (5000, len(x)))
        for name in x:
            diff = x[name] - y[name]
            lo, hi = np.quantile(diff.to_numpy()[draws].mean(1), [0.025, 0.975])
            out.append(
                dict(
                    metric=var,
                    source=name,
                    pairs=len(x),
                    windward=x[name].mean(),
                    lee=y[name].mean(),
                    difference=diff.mean(),
                    lo=lo,
                    hi=hi,
                )
            )
    pd.DataFrame(out).to_csv(OUT / "role_change.csv", index=False, float_format="%.5f")


def profiles(d):
    v = pd.read_csv(OUT / "profiles.csv").query("role in ['windward','lee']")
    sub = d[d.pair.isin(v.pair)]
    idx = pd.Index(range(-2000, 2001, 250))
    records, widths = [], []
    for key, g in v.groupby("model"):
        w = g.groupby("offset").n.sum().loc[idx]
        assert (w == len(sub)).all()
        p = (g.n * g.speed).groupby(g.offset).sum().loc[idx] / w
        assert np.isclose(p.at[0], sub[key + "c"].mean())
        # A 1 km line average with half-weighted endpoints. Not a 2D box filter.
        smooth = p.rolling(5, center=True).apply(
            lambda a: np.average(a, weights=[1, 2, 2, 2, 1]), raw=True
        )
        for x in idx:
            records.append(
                dict(
                    source=labels[key],
                    n=len(sub),
                    pairs=sub.pair.nunique(),
                    offset=x,
                    speed=p.at[x],
                    normalized=p.at[x] / sub.ref.mean(),
                    smooth1km=smooth.at[x],
                )
            )
        threshold = (p.at[-2000] + p.max()) / 2
        i = p.idxmax()
        j = i
        while j - 250 in p and p.at[j - 250] >= threshold:
            j -= 250
        lee = p.loc[250:]
        widths.append(
            dict(
                source=labels[key],
                peak_m=i,
                peak=p.at[i],
                windward_half_m=j,
                threshold=threshold,
                gain_to_minus500=p.at[-500] - p.at[-2000],
                crest=p.at[0],
                smooth_crest=smooth.at[0],
                lee_min_m=lee.idxmin(),
                lee_min=lee.min(),
                rebound_to_2000=lee.at[2000] - lee.min(),
            )
        )
    pd.DataFrame(records).to_csv(OUT / "sections.csv", index=False, float_format="%.6f")
    pd.DataFrame(widths).to_csv(OUT / "widths.csv", index=False, float_format="%.5f")


if __name__ == "__main__":
    d = pd.read_pickle("matches.pkl").query("sector in ['lee','windward']")
    a = d.groupby("pair")[["ridge", "flank", "distance", "offaxis", "axis", "dz"]].first()
    for station in ["ridge", "flank"]:
        for var in ["role", "Hdist", "Mdist"]:
            a[station + "_" + var] = a[station].map(
                SITES[var] if var != "role" else pd.read_csv(OUT / "sites.csv", index_col="id").role
            )
    a.join(pd.crosstab(d.pair, d.sector)).to_csv(OUT / "pairs.csv", float_format="%.3f")
    matched(d)
    profiles(d)
