"""Matched vector and direction verification on the SwissMetNet holdout subset."""

from datetime import datetime, timedelta
from pathlib import Path
import sys

import numpy as np
import pandas as pd


def observed(samples, end):
    """Return scalar mean and vector average of six meteorological wind reports."""
    times = pd.date_range(end=end, periods=6, freq="10min")
    s = samples.sort_values("time")
    if not s.time.tolist() == times.tolist() or s.meas_site.nunique() != 1:
        raise ValueError("need six unique, consecutive samples from one site")
    if not (
        s.dq.ge(4) & s["dq.1"].ge(4) & s.fkl010z0.between(0, 100) & s.dkl010z0.between(0, 360)
    ).all():
        raise ValueError("missing or invalid ten-minute observation")
    angle = np.radians(s.dkl010z0.to_numpy())
    speed = s.fkl010z0.to_numpy()
    return np.array(
        [speed.mean(), -(speed * np.sin(angle)).mean(), -(speed * np.cos(angle)).mean()]
    )


def angle_error(u, v, a, b):
    if np.any(np.hypot(u, v) < 1e-6) or np.any(np.hypot(a, b) < 1e-6):
        raise ValueError("undefined direction")
    return np.degrees(np.arctan2(np.abs(u * b - v * a), u * a + v * b))


def read_case(source, obsdir, mast, station, h):
    a = np.load(source / "annual-target.npz")
    c = np.load(source / "annual-context.npz")
    grid = np.load(source / "grid.npz")
    end = datetime(2020, 1, 1) + timedelta(hours=h)
    base = obsdir / end.strftime("%Y%m%dT%H")
    with np.load(base.with_suffix(".npz")) as hc:
        for ids in [c["ids"], grid["sites"], hc["sites"]]:
            np.testing.assert_array_equal(a["ids"], ids)
        m = a["smn"].astype(bool)
        ids = a["ids"][m]
        if (
            len(ids) != 19
            or set(a["ids"]) & set(c["context"])
            or hc["end"] != end.isoformat()
            or c["t"][h - 1] != h
            or a["t"][h - 1] != h
        ):
            raise ValueError("hour or holdout mismatch")
        site = pd.read_csv(station).set_index("site").loc[ids]
        np.testing.assert_allclose(site.obs, a["obs"][h - 1, m], atol=1e-5)
        np.testing.assert_allclose(site.hicar, hc["speed"][m], atol=1e-5)
        frame = pd.DataFrame(
            dict(
                hour=h,
                site=ids,
                tpi=site.tpi.to_numpy(),
                hicar_u=hc["east"][m],
                hicar_v=hc["north"][m],
            )
        )
    meta = pd.read_csv(mast)
    day = end.strftime("%Y-%m-%d")
    active = meta[(meta.since_date < day) & (meta.till_date.fillna("2099") > day) & meta.smn]
    selected = active.set_index("nat_abbr").loc[ids]
    distance = np.hypot(selected.e_coord - grid["sx"][m], selected.n_coord - grid["sy"][m])
    if len(selected) != len(ids) or not (distance < 2).all():
        raise ValueError("wind installation differs from the archived station")
    frame["ground_10m"] = ((selected.height_on_roof == 0) & (selected.height_ag == 10)).to_numpy()
    records = pd.read_csv(base.with_suffix(".csv"), sep=";")
    records["time"] = pd.to_datetime(records.termin.astype(str), format="%Y%m%d%H%M%S")
    rows = [observed(records[records.nat_abbr == name], end) for name in ids]
    frame[["obs_scalar", "obs_u", "obs_v"]] = np.stack(rows)
    np.testing.assert_allclose(frame.obs_scalar, site.obs, atol=0.051, rtol=0)
    for k in ("u", "v"):
        frame["rea_" + k] = c[f"NWP_{k.upper()}_10M_AV"][h - 1, -len(m) :][m]
        for name in ("base_diagnostic", "base_hybrid", "shear_diagnostic", "shear_hybrid"):
            frame[name + "_" + k] = site[name + "_" + k].to_numpy()
    if frame.isna().any().any():
        raise ValueError("unpaired stations")
    return frame


def score(source, obsdir, mast, folder):
    all_sites = pd.concat(
        [read_case(source, obsdir, mast, folder / f"sites-{h}.csv", h) for h in (313, 986, 4718)],
        ignore_index=True,
    )
    rows = []
    for group, subset in [("all", all_sites), ("ground_10m", all_sites[all_sites.ground_10m])]:
        for hour, f in [("pool", subset), *subset.groupby("hour")]:
            keep = f.obs_scalar >= 2.5
            for label in (
                "rea",
                "hicar",
                "base_diagnostic",
                "base_hybrid",
                "shear_diagnostic",
                "shear_hybrid",
            ):
                u, v = f[label + "_u"], f[label + "_v"]
                distance = np.hypot(u - f.obs_u, v - f.obs_v)
                angles = angle_error(u[keep], v[keep], f.obs_u[keep], f.obs_v[keep])
                rows.append(
                    dict(
                        group=group,
                        hour=hour,
                        method=label,
                        n=len(f),
                        vector_mae=distance.mean(),
                        vector_rmse=np.sqrt(np.mean(distance**2)),
                        nd=int(keep.sum()),
                        angle_mae=angles.mean(),
                        angle_rmse=np.sqrt(np.mean(angles**2)),
                    )
                )
    scores = pd.DataFrame(rows)
    print(scores.round(3).to_string(index=False))
    all_sites.to_csv("vectors.csv", mode="x", index=False)
    scores.to_csv("direction_scores.csv", mode="x", index=False)


if __name__ == "__main__":
    score(*(Path(s) for s in sys.argv[1:]))
