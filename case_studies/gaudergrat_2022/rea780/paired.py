"""Reproduce matched lidar, ridge and mast comparisons from validated local extracts."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from gates import BINS
from ml_report import events
from rea780.nested_beam import cell_index, rays, LV95
from surfaces import hourly, sampler, profiles
from verify import evaluate, match, metrics, read_rays

HICAR = {250: 6011061, 200: 6011059, 100: 6011065, 50: 6011202}
NESTS = {2: "I509", 3: "I255", 4: "I127"}
HOURS = {2: np.arange(13, 22), 3: np.arange(33, 42)}


def scalar(d, index, catalogue, name, dx):
    fields = hourly(d)
    native, common, check = [sampler(index, k) for k in ("native", 200, 100)]
    sign = catalogue.sign.unique().item()
    rows = []
    for shift in [0, -1]:
        hours = np.unique(catalogue.hour) + shift
        field = np.mean([fields[h] for h in hours], axis=0)
        for support, sample in [("native", native), ("LV95_250m", common)]:
            line = sample(field)[::int(sign)]
            p = line[435:1065].reshape(7, 90).mean(axis=1)
            delta = (np.nan if support == "native"
                     else np.max(abs(check(field)[::int(sign)] - line)))
            row = metrics(p)
            row.pop("reversal")
            rows.append(dict(run=name, model="ICON", dx=dx, support=support,
                             shift=shift, flow="SE" if sign < 0 else "NW",
                             hours=len(hours), scans=len(catalogue), quadrature_max=delta,
                             **row, **{str(k): v for k, v in zip(BINS, p)}))
    return pd.DataFrame(rows)


def mast(d, index, ctx, day, name):
    loc = np.isin(ctx["ids"], ["ARO", "WFJ"])
    x, y = ctx["x"][loc], ctx["y"][loc]
    cells = index(x, y)
    e, n = LV95.transform(d["lon"][cells], d["lat"][cells])
    df = pd.DataFrame(dict(station=ctx["ids"][loc], run=name,
                           dz=d["surface"][cells] - ctx["station_elevation"][loc],
                           distance=np.hypot(x - e, y - n)))
    fields = hourly(d)
    return pd.concat([df.assign(hour=h, speed=fields[h][cells]) for h in HOURS[day]])


def baselines(root, catalogue, days):
    scalar_lines, site_lines = [], []
    for dx, job in HICAR.items():
        label = f"H{dx}"
        with np.load(root / f"core-{job}-{job+1}.npz") as d, np.load(root / f"mlwind-{dx}.npz") as ml:
            assert d["dx"] == dx and d["extent"] == 32
            inputs = {k: d[k] for k in ["dx", "crs", "extent", "axis8", "time", "u10", "v10"]}
            scalar_lines.append(profiles(inputs, ml, catalogue, label))
        m = pd.read_csv(root / f"{label}-mast.csv")
        m = m[m.hour.isin(np.concatenate([HOURS[i] for i in days])) &
              m.station.isin(["WFJ", "ARO"])].copy()
        assert (m.mast_m == 10).all() and len(m) == 18 * len(days)
        for key, tag in [("hicar", label), ("ml_full", f"full{dx}"), ("ml_withheld", f"withheld{dx}")]:
            site = m[["station", "hour", "dz", "distance"]].copy()
            if key != "hicar":
                site[["dz", "distance"]] = np.nan
            site_lines.append(site.assign(run=tag, speed=m[key]))
        if dx == 250:
            obs = m[["station", "hour", "obs", "train", "interior"]]
        else:
            check = m.merge(obs, on=["hour", "station"], validate="one_to_one")
            np.testing.assert_allclose(check.obs_x, check.obs_y, equal_nan=True)
    return scalar_lines, site_lines, obs


def stations(lines, obs, out):
    m = pd.concat(lines).merge(obs, on=["hour", "station"], validate="many_to_one")
    assert not m.duplicated(["hour", "station", "run"]).any()
    m.to_csv(out / "stations.csv", index=False)
    ok = m.assign(valid=np.isfinite(m.speed + m.obs)).groupby(["station", "hour"]).valid.transform("all")
    m = m.loc[ok].copy()
    m["error"] = m.speed - m.obs
    m["ae"] = m.error.abs()
    m["day"] = m.hour // 24 + 2
    by = pd.concat([m, m.assign(day=0)]).groupby(["station", "day", "run"])
    summary = by.agg(hours=("ae", "size"), mae=("ae", "mean"), bias=("error", "mean"),
                     obs=("obs", "mean"), model=("speed", "mean"), dz=("dz", "mean"),
                     distance=("distance", "mean"))
    summary.to_csv(out / "station_scores.csv")


def comparison(root, scans, out, days, domains, matched=False):
    out.mkdir(parents=True, exist_ok=True)
    e = events(scans)
    assert e.groupby(e.rhe_clock.dt.day).size().to_dict() == {2: 12, 3: 5}
    e = e[e.rhe_clock.dt.day.isin(days)].copy()
    e["day"] = e.rhe_clock.dt.day
    e["rhe_clock"] = e.rhe_clock.astype(str)
    e.to_csv(out / "episodes.csv", index=False)
    gates = pd.read_csv(root / "gates.csv.gz")
    gates = gates[gates.event.isin(e.rhe_clock)]
    assert gates.accepted.all() and gates.event.nunique() == len(e)
    lines, masts, obs = baselines(root, e, days)
    prefixes = [root / f"H{dx}" for dx in HICAR]
    support = []
    runs = [(dom, NESTS[dom], "") for dom in domains if dom < 4 or not matched]
    if matched:
        runs.extend((dom, NESTS[dom].replace("I", "R"), "relax") for dom in domains)
    for dom, name, tag in runs:
        parts = []
        for day in days:
            with np.load(root / "icon" / f"{tag}may{day}_d0{dom}.npz") as data:
                d = dict(data)
            assert str(d["cycle"]) == f"2022050{day}00"
            np.testing.assert_array_equal(d["time"], np.arange((HOURS[day][0]-1)*3600,
                                                               HOURS[day][-1]*3600+1, 300))
            sub = e[e.day == day]
            part = rays(d, gates[gates.event.isin(sub.rhe_clock)])
            parts.append(part)
            index = cell_index(d)
            lines.append(scalar(d, index, sub, name, int(name[1:])))
            with np.load(root / "context.npz") as ctx:
                masts.append(mast(d, index, ctx, day, name))
            for zone in BINS:
                g = part[(part["shift"] == 0) & (part["mode"] == "RHE") & part.valid &
                         ((part.offset - sub.sign.iloc[0]*zone).abs() < 45)]
                support.append(dict(day=day, run=name, offset=zone, valid=len(g),
                                    asl=g.asl_linear.count(), agl=g.agl_linear.count(),
                                    dz=(g.surface-g.terrain).median(), clearance=(g.z-g.surface).median()))
        pd.concat(parts).to_csv(out / f"{name}-rays.csv.gz", index=False)
        prefixes.append(out / name)
    pd.DataFrame(support).to_csv(out / "support.csv", index=False)
    stations(masts, obs, out)
    pd.concat(lines).to_csv(out / "scalar.csv", index=False)
    data, names = read_rays(prefixes)
    data = data[data.event.isin(e.rhe_clock)]
    assert len(data) == 2*len(gates)
    p = match(data, names, e)
    p.to_csv(out / "profiles.csv", index=False)
    per, totals = evaluate(p, names)
    per.to_csv(out / "event_scores.csv", index=False)
    totals.to_csv(out / "scores.csv", index=False)
    print(totals.query("mode == 'RHE' and shift == 0 and test == 'primary'")[
        ["flow", "run", "events", "mae", "bias", "sign_agreement", "mean_deficit", "obs_deficit"]
    ].round(3).to_string(index=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("scans", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--days", type=int, choices=HOURS, nargs="+", default=[2, 3])
    p.add_argument("--matched", action="store_true", help="add all three nests at relaxation 0.02")
    p.add_argument("--domains", type=int, choices=NESTS, nargs="+")
    args = p.parse_args()
    if args.domains is None:
        args.domains = [2, 3, 4] if args.matched else [2, 3]
    comparison(**vars(args))
