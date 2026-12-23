"""Directional comparisons with matched hour and station-pair weighting."""

from sample import OUT, reference, SITES, CONV, wrap, covered
import pandas as pd
import numpy as np
import pickle

labels = {"O": "IMIS", "H": "HICAR", "M": "MLWind grid", "B": "MLWind withheld", "R": "REA-L"}


def scores(d, group):
    rows = []
    for sector, u in d.groupby("sector"):
        for k, name in labels.items():
            if u[k + "s"].isna().any() or u[k + "c"].isna().any():
                continue
            c = u[k + "c"]
            s = u[k + "s"]
            contrast = c - s
            q = dict(
                group=group,
                sector=sector,
                source=name,
                n=len(u),
                pairs=u.pair.nunique(),
                days=(u.hour // 24).nunique(),
                upstream=u.ref.mean(),
                crest=c.mean(),
                flank=s.mean(),
                crest_over_ref=c.mean() / u.ref.mean(),
                flank_over_ref=s.mean() / u.ref.mean(),
                flank_over_crest=s.mean() / c.mean(),
                crest_minus_flank=contrast.mean(),
                crest_MAE=abs(c - u.Oc).mean(),
                flank_MAE=abs(s - u.Os).mean(),
                contrast_MAE=abs(contrast - u.Oc + u.Os).mean(),
            )
            if k in "OHR" and sector == "lee":
                ok = u.os.notna() & u.oc.notna() & (u.oc >= 1)
                q["reverse_hours"] = ok.sum()
                q["reverse_pct"] = 100 * (u.loc[ok, k.lower() + "s"] <= -1).mean()
            rows.append(q)
    return rows


def bootstrap(d):
    # Resample whole synchronous 72-hour periods across all gauges.
    rng = np.random.default_rng(202012)
    w = rng.multinomial(122, np.ones(122) / 122, 2500)
    records = []
    for role in ["windward", "lee"]:
        sub = d[d.sector == role]
        block = sub.hour.to_numpy() // 72

        def sums(a):
            return np.bincount(block, weights=np.asarray(a, float), minlength=122)

        for k in "OHMRB":
            c = sub[k + "c"]
            s = sub[k + "s"]
            vals = {
                "crest": (c, np.ones(len(c))),
                "flank": (s, np.ones(len(s))),
                "flank_over_crest": (s, c),
                "contrast": (c - s, np.ones(len(c))),
                "contrast_bias": (c - s - sub.Oc + sub.Os, np.ones(len(c))),
                "MAE_contrast": (abs(c - s - sub.Oc + sub.Os), np.ones(len(c))),
            }
            if role == "lee" and k in "OHR":
                sel = sub.os.notna() & sub.oc.notna() & (sub.oc >= 1)
                vals["reverse_pct"] = (100 * ((sub[k.lower() + "s"] <= -1) & sel), sel)
            for metric, (v, den) in vals.items():
                sim = (w @ sums(v)) / (w @ sums(den))
                lo, hi = np.quantile(sim, [0.025, 0.975])
                records.append(
                    dict(
                        sector=role,
                        source=labels[k],
                        metric=metric,
                        value=np.sum(v) / np.sum(den),
                        lo=lo,
                        hi=hi,
                    )
                )
    return pd.DataFrame(records)


def triple():
    with open("obs2020.pkl", "rb") as f:
        data = pickle.load(f)
    c = "FAE1"
    assert covered(SITES.loc[[c, "ADE3", "FAE2"]]).all()
    ref = reference(data, c)
    a = abs(wrap(ref.direction - SITES.axis[c] - CONV[c]))
    # Positive LV95 normal points southeast (ADE3). Require true inflow
    # from the same half-plane as the upwind sensor.
    rows = []
    for side, up, down, ok in [("SSE", "ADE3", "FAE2", a <= 35), ("NNW", "FAE2", "ADE3", a >= 145)]:
        use = ok & ref.good
        for k in [up, c, down]:
            use &= data[k].O.notna()
        for k in "OHMR":
            x, y, z = (data[n][k][use] for n in [up, c, down])
            rows.append(
                dict(
                    inflow=side,
                    up=up,
                    down=down,
                    n=use.sum(),
                    days=(x.index - pd.Timedelta(hours=1)).normalize().nunique(),
                    model=labels[k],
                    approach=x.mean(),
                    crest=y.mean(),
                    lee=z.mean(),
                    gain=y.mean() - x.mean(),
                    shelter=y.mean() - z.mean(),
                    approach_over_ref=x.mean() / ref.ref[use].mean(),
                    crest_over_approach=y.mean() / x.mean(),
                    lee_over_crest=z.mean() / y.mean(),
                )
            )
    return pd.DataFrame(rows)


def run():
    d = pd.read_pickle("matches.pkl")
    paired = d[d.sector.isin(["windward", "lee"])]
    print("pooled", len(d), "cross", len(paired), "median upstream km", paired.km.median())
    groups = {
        "all": d,
        "network_holdout": d.dropna(subset=["Bc", "Bs"]),
        "aligned": d[d.offaxis <= 30],
        "strict_cross": d[(d.angle <= 20) | (d.angle >= 160)],
        "low_relief_error": d[d.ridge.map(lambda k: abs(SITES.Hz[k] - SITES.Mz[k])) <= 50],
        "cooler_crest": d[d.theta <= 0],
        "stable_proxy": d[d.theta > 0],
        "weaker": d[d.ref < 6],
        "stronger": d[d.ref >= 6],
        "little_snow_at_flank": d[d.snow < 10],
    }
    for key, v in d.groupby("pair"):
        groups[key] = v
    for lo, hi in [(300, 800), (800, 1200), (1200, 1801)]:
        groups[f"d{lo}"] = d[d.distance.between(lo, hi, inclusive="left")]
    summary = pd.DataFrame([r for group, sub in groups.items() for r in scores(sub, group)])
    summary.to_csv(OUT / "scores.csv", index=False, float_format="%.5f")
    bootstrap(d).to_csv(OUT / "intervals.csv", index=False, float_format="%.5f")
    triple().to_csv(OUT / "albristhorn.csv", index=False, float_format="%.4f")
    print(
        summary[
            summary.group.isin(["all", "network_holdout"])
            & summary.sector.isin(["windward", "lee"])
        ]
        .round(2)
        .to_string(index=False)
    )


if __name__ == "__main__":
    run()
