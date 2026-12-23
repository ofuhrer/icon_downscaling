"""Restrict the comparison to original SEK test sites and compare GP contexts."""

import pandas as pd
import numpy as np
from sample import OUT
from score import scores, labels

if __name__ == "__main__":
    meta = pd.read_csv(OUT / "sites.csv", index_col="id")
    d = pd.read_pickle("matches.pkl")
    u = np.load("../sek2020/annual-prod.npz")
    assert np.array_equal(u["t"], np.arange(1, 8785))
    checks = []
    test = []
    for pair, g in d.groupby("pair"):
        sites = pair.split("-")
        v = g.copy()
        for suffix, site in zip("cs", sites):
            if meta.role[site] != "test":
                continue
            v["P" + suffix] = u["pred"][g.hour, list(u["ids"]).index(meta.sid[site])]
            for role, group in v.groupby("sector"):
                for k, name in {**labels, "P": "MLWind 685"}.items():
                    x = group[k + suffix]
                    y = group["O" + suffix]
                    checks.append(
                        dict(
                            pair=pair,
                            site=site,
                            position="crest" if suffix == "c" else "flank",
                            sector=role,
                            n=len(x),
                            source=name,
                            speed=x.mean(),
                            bias=(x - y).mean(),
                            mae=abs(x - y).mean(),
                        )
                    )
        if {"Ps", "Pc"} <= set(v):
            result = scores(v, pair)
            v["Bc"], v["Bs"] = v.Pc, v.Ps
            for row in scores(v, pair):
                if row["source"] == labels["B"]:
                    row["source"] = "MLWind 685"
                    result.append(row)
            test.extend(result)
    pd.DataFrame(checks).to_csv(OUT / "test_masts.csv", index=False, float_format="%.5f")
    pd.DataFrame(test).to_csv(OUT / "test_pairs.csv", index=False, float_format="%.5f")
