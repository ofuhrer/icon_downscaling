"""Compare native spatial detail and strong-wind detection. No station data enter map contrasts."""

import sys
from pathlib import Path
import pandas as pd
import numpy as np
from scipy.ndimage import uniform_filter


def compare(out):
    g = np.load("grid.npz")
    labels = {"H": "HICAR", "M": "MLWind", "R": "REA-L"}
    models = {key: np.load("atlas" + key + ".npz") for key in labels}
    names = ["mean", "p95", "maximum", "daily_peak", "below12", "in12_90", "in50_90", "above90"]
    period = ["annual", "DJF", "MAM", "JJA", "SON", *[f"{m:02}" for m in range(1, 13)]]
    ch = g["swiss"]
    hmask = g["interior"]
    y, x = np.nonzero(ch)
    blocks = (y // 4) * 370 + (x // 4)
    hy, hx = g["b"][hmask], g["a"][hmask]
    hb = ((hy - 1059000) // 1000).astype(int) * 370 + ((hx - 2474000) // 1000).astype(int)
    full = (np.bincount(blocks, minlength=98050) == 16) & (np.bincount(hb, minlength=98050) >= 22)
    dem = g["dem"]
    tpi = (dem - uniform_filter(dem, size=9))[ch]
    z = dem[ch]
    classes = {
        "all": np.ones_like(z, dtype=bool),
        "below1000": z < 1000,
        "1000–2000": (z >= 1000) & (z < 2000),
        "2000–3000": (z >= 2000) & (z < 3000),
        "above3000": z >= 3000,
        "valley": tpi < -100,
        "ridge": tpi > 100,
    }
    t = []
    scales = []
    cycles = []
    bysource = {}
    for key, f in models.items():
        a = f["annual"]
        assert np.allclose(a.mean(axis=1, dtype=float), f["cycle"][0])
        print(labels[key], np.round(f["cycle"][0], 4))
        for n, row in zip(period, f["cycle"]):
            cycles.append(dict(model=labels[key], period=n, **dict(zip(names, row))))
        ids = hb if key == "H" else blocks
        cnt = np.bincount(ids, minlength=98050)

        def avg(v):
            return np.bincount(ids, weights=v, minlength=98050)[full] / cnt[full]

        for k, stat in enumerate(names):
            v = a[k].astype(float)
            sd = np.sqrt(np.maximum(0, avg(v * v) - avg(v) ** 2))
            scales.append(
                dict(
                    model=labels[key],
                    metric=stat,
                    cells=len(sd),
                    median_within_km_sd=np.median(sd),
                    mean_within_km_sd=sd.mean(),
                    native_mean=v.mean(),
                    coarse_mean=f["regional"][k].mean(),
                    native_max=v.max(),
                    coarse_max=f["regional"][k].max(),
                )
            )
        if key == "H":
            index = np.cumsum(hmask.ravel()) - 1
            dest = g["match"]
            aligned = a[:, index[dest]]
            aligned[:, ~hmask.ravel()[dest]] = np.nan
        else:
            aligned = a
        bysource[key] = aligned
    valid = np.isfinite(bysource["H"][0])
    for group, sel in classes.items():
        v = valid & sel
        for key, ar in bysource.items():
            t.append(
                dict(
                    group=group,
                    cells=v.sum(),
                    model=labels[key],
                    **dict(zip(names, ar[:, v].mean(axis=1, dtype=float))),
                )
            )
    terrain = pd.DataFrame(t)
    terrain.to_csv(out / "terrain.csv", index=False, float_format="%.6f")
    print(terrain.pivot(index="group", columns="model", values="mean").round(3))
    pd.DataFrame(scales).to_csv(out / "scale.csv", index=False, float_format="%.6f")
    pd.DataFrame(cycles).to_csv(out / "indicators.csv", index=False, float_format="%.6f")
    print("pairs", valid.sum(), "matched blocks", full.sum())
    a = np.load("annual-target.npz")
    y = a["obs"]
    p = np.load("annual-prod.npz")["pred"]
    h = np.load("annualH.npz")["station"][:, 0]
    scores = []
    frequent = np.isin(a["ids"], ["CHA", "COV", "PIL"])
    for net, sites in [
        ("SMN", a["smn"]),
        ("SPN", a["spn"]),
        ("SMN without CHA COV PIL", a["smn"].astype(bool) & ~frequent),
        ("CHA COV PIL", frequent),
        ("SMN without CHA", a["smn"].astype(bool) & (a["ids"] != "CHA")),
    ]:
        ok = np.isfinite(y) & sites.astype(bool)
        for name, field in [
            ("HICAR", h),
            ("MLWind", p),
            ("REA-L", a["rea"]),
            ("H 1km", models["H"]["sites"]),
        ]:
            for threshold in [5, 8, 10, 15]:
                event = (y > threshold) & ok
                positive = (field > threshold) & ok
                hit = (event & positive).sum()
                miss = (event & ~positive).sum()
                false = (~event & positive).sum()
                scores.append(
                    dict(
                        network=net,
                        model=name,
                        threshold=threshold,
                        hits=hit,
                        misses=miss,
                        false_alarms=false,
                        CSI=hit / (hit + miss + false),
                        POD=hit / (hit + miss),
                        precision=hit / max(hit + false, 1),
                    )
                )
    df = pd.DataFrame(scores)
    df.to_csv(out / "events.csv", index=False, float_format="%.6f")
    print(df[df.threshold == 8].round(3))
    s = pd.read_csv(out / "stations.csv")
    med = s.groupby(["region", "model"])[["bias", "mae", "rmse", "r", "p95_bias"]].mean()
    med.insert(0, "sites", s.groupby(["region", "model"]).size())
    med.to_csv(out / "regions.csv", float_format="%.6f")
    q = np.load("annualtrace.npz")
    pd.DataFrame(q["table"], columns=q["columns"]).to_csv(
        out / "extremes.csv", float_format="%.6f", index=False
    )
    v = np.load("profile.npz")
    z = v["z"]
    columns = ["hour", "H10", "max10min", "median3", "median21"] + [
        f"{field}{i}"
        for field, levels in [
            ("H", [50, 75, 100, 125, 150, 200, 250]),
            ("u", [10, 50, 75, 100, 125, 150, 200, 250]),
            ("v", [10, 50, 75, 100, 125, 150, 200, 250]),
        ]
        for i in levels
    ]
    df = pd.DataFrame(z, columns=columns)
    df["endUTC"] = pd.Timestamp("2020-01-01") + pd.to_timedelta(df.hour, unit="h")
    df["MLWind"] = v["ml"]
    df["REA-L"] = v["rea"]
    df.to_csv(out / "profile.csv", index=False, float_format="%.5f")


if __name__ == "__main__":
    compare(Path(sys.argv[1]))
