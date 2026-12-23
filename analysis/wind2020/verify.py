"""Score exactly paired hours by station, region, time and wind regime."""

import sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.special import ndtri, ndtr


def errors(v, y):
    d = v - y
    return dict(
        mean=np.mean(v),
        bias=np.mean(d),
        mae=np.mean(abs(d)),
        rmse=np.sqrt(np.mean(d**2)),
        r=np.corrcoef(y, v)[0, 1],
        p95=np.quantile(v, 0.95),
        p95_bias=np.quantile(v, 0.95) - np.quantile(y, 0.95),
        above8=100 * (v > 8).mean(),
        below12=100 * (v < 12 / 3.6).mean(),
    )


def verify(out):
    geo = np.load("grid.npz")
    a = np.load("annual-target.npz")
    h = np.load("annualH.npz")["station"]
    p = np.load("annual-prod.npz")
    exp = np.load("annual-experiment.npz")
    classification = pd.read_csv(
        "eval/mlwind_evaluation/resources/station_classification.csv", index_col=0
    )
    days = pd.date_range("2020-01-01", periods=8784, freq="h")
    ids = a["ids"]
    for other in [p, exp]:
        assert np.array_equal(ids, other["ids"]) and np.array_equal(other["t"], np.arange(1, 8785))
    assert np.array_equal(geo["sites"], ids)
    assert np.array_equal(a["t"], p["t"])
    smn = a["smn"].astype(bool)
    spn = a["spn"].astype(bool)
    assert smn.sum() == 19 and spn.sum() == 29
    assert np.all(geo["dist"][0, smn | spn] < 150)

    y = a["obs"].astype(float)
    z0 = geo["topo"].ravel()[geo["loc"][0]]
    models = {
        "HICAR": h[:, 0],
        "MLWind": p["pred"],
        "REA-L": a["rea"],
        "ML experiment": exp["pred"],
        "H land": h[:, 1],
        "H terrain": h[:, 2],
    }
    if Path("atlasH.npz").exists():
        models["H 1km"] = np.load("atlasH.npz")["sites"]
    data = []
    cycles = []
    prob = []
    g = []
    xs = np.flatnonzero(smn | spn)
    ok = np.isfinite(y)
    for v in models.values():
        assert np.all(np.isfinite(v[:, xs])) and (v[:, xs] >= 0).all()
    for i in xs:
        code = ids[i]
        reg = classification.loc[code].iloc[4:] if smn[i] else None
        group = reg[reg].index[0] if smn[i] else "partner"
        row = dict(
            station=code,
            network="SMN" if smn[i] else "SPN",
            region=group,
            elev=geo["alt"][i],
            grid_height=z0[i],
            distance=geo["dist"][0, i],
            easting=geo["sx"][i],
            northing=geo["sy"][i],
            hours=int(ok[:, i].sum()),
        )
        observed = y[ok[:, i], i]
        for name, v in {"Observed": y, **models}.items():
            data.append({**row, "model": name, **errors(v[ok[:, i], i], observed)})
        # Equally spaced probability midpoints approximate the integral of the quantile loss.
        for name, obj in [("MLWind", p), ("ML experiment", exp)]:
            mu = obj["mu"][ok[:, i], i].astype(float)
            sd = obj["sd"][ok[:, i], i].astype(float)
            q = (np.arange(101) + 0.5) / 101
            u = mu[:, None] + sd[:, None] * ndtri(q)
            pred = 4.44247173 / (0.05396506 + np.exp(-0.72727179 * u))
            err = observed[:, None] - pred
            crps = 2 * np.mean((q - (err < 0)) * err)
            pit = ndtr((-np.log(4.44247173 / observed - 0.05396506) / 0.72727179 - mu) / sd)
            prob.append(
                {
                    **row,
                    "model": name,
                    "CRPS": crps,
                    "coverage80": np.mean((pit >= 0.1) & (pit <= 0.9)),
                    "PIT_mean": pit.mean(),
                    **{
                        f"pit_bin{b}": v / len(pit)
                        for b, v in enumerate(np.histogram(pit, bins=np.linspace(0, 1, 11))[0])
                    },
                }
            )
    df = pd.DataFrame(data)
    df.to_csv(out / "stations.csv", index=False, float_format="%.6f")
    pd.DataFrame(prob).to_csv(out / "probability.csv", index=False, float_format="%.6f")
    for net, m in [("SMN", smn), ("SPN", spn), ("Swiss", spn | smn)]:
        mask = ok & m
        for period, sub in [
            ("year", np.ones(len(days), bool)),
            ("Sabine", days.dayofyear == 41),
            ("archive", a["t"] <= 8760),
            ("strong", None),
        ]:
            keep = mask & (y > 8) if sub is None else mask & sub[:, None]
            for name, v in {"Observed": y, **models}.items():
                g.append(
                    dict(
                        network=net,
                        period=period,
                        model=name,
                        hours=keep.sum(),
                        **errors(v[keep], y[keep]),
                    )
                )
        for kind, codes in [("month", days.month), ("end_utc", (days.hour + 1) % 24)]:
            for k in np.unique(codes):
                ii = codes == k
                for name, v in {"Observed": y, **models}.items():
                    d = np.where(mask[ii][:, m], v[ii][:, m], np.nan)
                    ref = y[ii][:, m]
                    eligible = np.isfinite(d).any(0)
                    d = d[:, eligible]
                    ref = ref[:, eligible]
                    cycles.append(
                        dict(
                            network=net,
                            period=kind,
                            number=k,
                            model=name,
                            sites=eligible.sum(),
                            mean=np.nanmean(np.nanmean(d, axis=0)),
                            mae=np.nanmean(np.nanmean(abs(d - ref), axis=0)),
                        )
                    )
    pd.DataFrame(g).to_csv(out / "pooled.csv", index=False, float_format="%.6f")
    pd.DataFrame(cycles).to_csv(out / "cycles.csv", index=False, float_format="%.6f")
    # Seven-day paired circular bootstrap, same blocks at every site.
    rng = np.random.default_rng(2020)
    draw = (rng.integers(0, 366, (2000, 53, 1)) + np.arange(7)) % 366
    draw = draw.reshape(2000, -1)[:, :366]
    weights = np.stack([np.bincount(v, minlength=366) for v in draw])
    rows = []
    for net, m in [("SMN", smn), ("SPN", spn)]:
        for one, two in [
            ("HICAR", "REA-L"),
            ("HICAR", "MLWind"),
            ("MLWind", "REA-L"),
            ("HICAR", "H 1km"),
        ]:
            if two not in models:
                continue
            delta = abs(models[one][:, m] - y[:, m]) - abs(models[two][:, m] - y[:, m])
            tot = np.nansum(delta.reshape(366, 24, -1), axis=1)
            n = np.isfinite(delta).reshape(366, 24, -1).sum(1)
            sampled = np.nanmean(weights @ tot / np.maximum(weights @ n, 1), axis=1)
            rows.append(
                dict(
                    network=net,
                    first=one,
                    second=two,
                    mae_delta=np.nanmean(delta, axis=0).mean(),
                    lo=np.quantile(sampled, 0.025),
                    hi=np.quantile(sampled, 0.975),
                )
            )
    pd.DataFrame(rows).to_csv(out / "differences.csv", index=False, float_format="%.6f")
    print(
        df.groupby(["network", "model"])[["mean", "bias", "mae", "rmse", "r", "p95", "above8"]]
        .mean()
        .round(3)
    )
    print(pd.DataFrame(rows).round(3))
    print(
        pd.DataFrame(prob)
        .groupby(["network", "model"])[["CRPS", "coverage80", "PIT_mean"]]
        .mean()
        .round(3)
    )


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
