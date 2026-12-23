"""Matched radial profiles and station summaries. Keep flow sign fixed by observation."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from gates import BINS, qc, select


def metrics(p):
    # Missing bins stay missing. A width touching either end is censored.
    p = np.asarray(p, dtype=float)
    if len(p) != 7 or not np.isfinite(p).all():
        return {}
    excess = p[3] - (p[0] + p[6]) / 2
    peak = np.flatnonzero(p == p.max())
    offset = BINS[peak[0]] if len(peak) == 1 else np.nan
    width = np.nan
    if excess > 0:
        d = p - (p[3] - 0.5 * excess)
        left = np.flatnonzero((BINS < 0) & (d <= 0))
        right = np.flatnonzero((BINS > 0) & (d <= 0))

        def zero(left_idx):
            return BINS[left_idx] - 90 * d[left_idx] / (d[left_idx + 1] - d[left_idx])

        if left.size and right.size:
            width = zero(right[0] - 1) - zero(left[-1])
    return dict(
        approach=p[0],
        crest=p[3],
        lee=p[-1],
        rise=p[3] - p[0],
        deficit=p[3] - p[-1],
        excess=excess,
        peak=p.max(),
        peak_m=offset,
        edge_peak=bool(abs(offset) == 270),
        width_m=width,
        reversal=bool(p[3] >= 0.50 and max(p[5:]) <= -0.25),
        recovery=p[-1] - min(p[4:]),
    )


def read_rays(prefixes):
    ids = ["event", "mode", "gate", "shift"]
    data = None
    names = []
    for prefix in prefixes:
        a = pd.read_csv(str(prefix) + "-rays.csv.gz")
        name = Path(prefix).name
        if name in names or name in {
            "obs",
            "event",
            "mode",
            "flow",
            "shift",
            "test",
            "offset_m",
            "n",
        }:
            raise ValueError("give each model run a distinct prefix")
        names.append(name)
        variants = ["asl_linear", "asl_nearest", "agl_linear"]
        a = a.rename(columns={k: f"{name}_{k}" for k in variants})
        if data is None:
            data = a
        else:
            data = data.merge(
                a[ids + ["obs"] + [name + "_" + k for k in variants]],
                on=ids,
                validate="one_to_one",
                suffixes=("", "_check"),
            )
            np.testing.assert_allclose(data.pop("obs_check"), data.obs, equal_nan=True)
    return data, names


def match(data, names, events):
    rows = []
    e = events.set_index("rhe_clock")
    variants = [
        ("primary", "asl_linear", 0),
        ("clearance", "agl_linear", 0),
        ("nearest_time", "asl_nearest", 0),
        ("minus45", "asl_linear", -45),
        ("plus45", "asl_linear", 45),
        ("footprint250", "asl_linear", 0),
        ("snr", "asl_linear", 0),
        ("common_height", "asl_linear", 0),
    ]
    for (event, mode, shift), group in data.groupby(["event", "mode", "shift"]):
        if event not in e.index:
            continue
        sign = int(e.loc[event, "sign"])
        assert group.accepted.all() and set(np.sign(group.ref)) == {sign}
        for test, field, offset in variants:
            if mode == "RHI" and test in ("minus45", "plus45", "footprint250"):
                continue
            wide = test == "footprint250"
            bins = [-180, 0, 180] if wide else BINS
            ref = test == "primary" and mode == "RHI"
            for mid in [*bins, *([None] if ref else [])]:
                if mid is None:
                    sel = select(group, "ref", 0)
                elif wide:
                    sel = (group.offset - mid * sign).abs() < 125
                else:
                    sel = select(group, mode, mid * sign + offset)
                sub = group[sel].copy()
                cols = [name + "_" + field for name in names]
                valid = sub.valid & np.isfinite(sub[cols]).all(axis=1)
                if test == "snr":
                    valid &= sub.snr > 1
                if test in ("clearance", "common_height"):
                    for name in names:
                        valid &= np.isfinite(sub[name + "_agl_linear"] + sub[name + "_asl_linear"])
                sub["valid"] = valid
                value = qc(sub)
                if not np.isfinite(value):
                    continue
                row = dict(
                    event=event,
                    mode="reference" if mid is None else mode,
                    shift=shift,
                    flow="NW" if sign > 0 else "SE",
                    test=test,
                    offset_m=0 if mid is None else mid,
                    n=int(valid.sum()),
                    obs=sign * value,
                )
                for name, k in zip(names, cols):
                    row[name] = sign * np.median(sub.loc[valid, k])
                rows.append(row)
    return pd.DataFrame(rows)


def evaluate(profiles, names):
    per_event, detail = [], []
    keys = ["mode", "flow", "shift", "test"]
    for values, group in profiles.groupby(keys):
        meta = dict(zip(keys, values))
        bins = (
            [0]
            if meta["mode"] == "reference"
            else ([-180, 0, 180] if meta["test"] == "footprint250" else BINS)
        )
        complete = group.groupby("event").size()
        use = group[group.event.isin(complete[complete == len(bins)].index)]
        if use.empty:
            continue
        for event, q in use.groupby("event"):
            q = q.sort_values("offset_m")
            for name in ["obs", *names]:
                p = q[name].to_numpy()
                diff = p - q.obs.to_numpy()
                per_event.append(
                    dict(
                        **meta,
                        event=event,
                        run=name,
                        mae=np.mean(abs(diff)),
                        bias=diff.mean(),
                        **metrics(p),
                    )
                )
        for name in names:
            err = use[name] - use.obs
            pivot = use.groupby("offset_m")[[name, "obs"]].mean()
            line = metrics(pivot[name])
            obs = metrics(pivot.obs)
            count = use.event.nunique()
            ev = err.abs().groupby(use.event).mean()
            loo = (ev.sum() - ev) / (count - 1) if count > 1 else ev * np.nan
            detail.append(
                dict(
                    **meta,
                    run=name,
                    events=count,
                    bins=len(bins),
                    mae=err.abs().mean(),
                    bias=err.mean(),
                    rmse=np.sqrt(np.mean(err**2)),
                    sign_agreement=np.mean(np.sign(use[name]) == np.sign(use.obs)),
                    omit_min=loo.min(),
                    omit_max=loo.max(),
                    **{"mean_" + k: v for k, v in line.items()},
                    **{"obs_" + k: v for k, v in obs.items()},
                )
            )
    return pd.DataFrame(per_event), pd.DataFrame(detail)


def station_scores(prefixes):
    frames = []
    for prefix in prefixes:
        f = pd.read_csv(str(prefix) + "-mast.csv")
        f["run"] = Path(prefix).name
        frames.append(f)
    f = pd.concat(frames)
    f = f[f.hour.isin(np.r_[13:22, 33:42]) & f.mast_m.eq(10) & f.obs.notna()]
    f = f[f.groupby(["hour", "station"]).run.transform("nunique") == len(prefixes)]
    rows = []
    for (name, st), v in f.groupby(["run", "station"]):
        for model in ["hicar", "ml_withheld", "ml_full"]:
            error = v[model] - v.obs
            rows.append(
                dict(
                    run=name,
                    station=st,
                    source=model,
                    interior=bool(v.interior.all()),
                    training_site=bool(v.train.any()),
                    dz=v.dz.iloc[0],
                    distance=v.distance.iloc[0],
                    n=len(v),
                    mae=error.abs().mean(),
                    bias=error.mean(),
                    rmse=np.sqrt(np.mean(error**2)),
                    interval_mae=(v.hicar - v.right_endpoint).abs().mean()
                    if model == "hicar"
                    else np.nan,
                )
            )
    return pd.DataFrame(rows)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("events", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("prefixes", nargs="+")
    a = p.parse_args()
    data, names = read_rays(a.prefixes)
    profiles = match(data, names, pd.read_csv(a.events))
    if profiles.empty:
        raise SystemExit("No selected observation windows overlap the runs.")
    per, score = evaluate(profiles, names)
    a.out.mkdir(parents=True, exist_ok=True)
    for name, frame in [
        ("profiles", profiles),
        ("events", per),
        ("scores", score),
        ("mast_score", station_scores(a.prefixes)),
    ]:
        frame.to_csv(a.out / (name + ".csv"), index=False, float_format="%.6f")
    print(score[score.test == "primary"].iloc[:, :11].to_string(index=False))


if __name__ == "__main__":
    main()
