"""Diagnose the May 2022 Gaudergrat trace. Run in a private staging directory."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy.ndimage import label, maximum_filter
from scipy.signal import fftconvolve

START = pd.Timestamp("2022-05-02")
POINT = (110, 80)
INNER = np.s_[38:123, 38:123]
WINDOWS = [15, 17, 20, 37]
SITES = ["MMSAS", "DAV", "GRDAP", "SRS", "WFJ"]


def speed(a):
    assert a.shape[1] == 2
    return np.hypot(a[:, 0], a[:, 1])


def hour(a, n):
    assert len(a) == 41 * n + 1
    return np.stack(
        [
            (0.5 * a[i] + a[i + 1 : i + n].sum(axis=0) + 0.5 * a[i + n]) / n
            for i in range(0, 41 * n, n)
        ]
    )


def bearing(uv):
    return np.rad2deg(np.arctan2(-uv[:, 0], -uv[:, 1])) % 360


def fields(run):
    f = np.load(f"run-{run}.npz")
    return {k: f[k] for k in f.files}


def corridor(d):
    x, y = np.meshgrid(d["axis"], d["axis"])
    inside = (abs(x) <= 8000) & (y <= 8000) & (y >= 2000)
    area, _ = label(inside & (d["terrain"] <= 1100), structure=np.ones((3, 3)))
    v = area == area[POINT]
    assert v.sum() == 500 and area[POINT] != 0
    return v


def relief(z):
    r = np.arange(-20, 21)
    dist = r[:, None] ** 2 + r**2
    kernel = ((dist > 0) & (dist <= 400)).astype(float)
    return z - fftconvolve(z, kernel / kernel.sum(), mode="same")


def traces(d, surf, runs, masks):
    out = []
    # Match the diagnostic speed and the model speed by averaging scalar speeds.
    # Compare target stages at the two hourly endpoints before time integration.
    lookup = dict(zip(d["hours"], d["native"]))
    x, y = np.meshgrid(d["axis"], d["axis"])
    v = masks["corridor"]
    axis = np.linalg.eigh(np.cov([x[v], y[v]]))[1][:, -1]
    axis *= np.sign(axis[0])
    normal = np.array([-axis[1], axis[0]])
    print("Corridor unit vector east/north", axis)
    for region, mask in masks.items():
        sel = mask[INNER]
        assert sel.sum() == mask.sum()
        ref = hour(surf[:, :, mask], 6)
        hourly_speed = hour(speed(surf[:, :, mask]), 6)
        for h in range(1, 42):
            row = dict(
                region=region, end_utc=START + pd.Timedelta(hours=h), hour=h, cells=mask.sum()
            )
            row["rea10"] = hourly_speed[h - 1].mean()
            row["rea10_along"] = axis @ ref[h - 1].mean(-1)
            row["rea10_cross_abs"] = np.abs(normal @ ref[h - 1]).mean()
            if h - 1 in lookup and h in lookup:
                pair = np.stack([lookup[h - 1], lookup[h]])
                for i, key in enumerate(["native_low", "horizontal"]):
                    row[key] = speed(pair[:, :, i][:, :, mask]).mean()
            row["prepared"] = speed(d["prepared"][h - 1 : h + 1, :, mask]).mean()
            for key, run in runs.items():
                pair = run["uv"][h - 1 : h + 1]
                for i, stage in enumerate(["base", "shelter", "thermal", "projection"]):
                    # Select the stage first so advanced indexing leaves time and component first.
                    samples = pair[:, i][:, :, sel]
                    assert samples.shape == (2, 2, sel.sum())
                    row[key + "_" + stage] = speed(samples).mean()
                for name, f, m in [("mass", run["model"], sel), ("final", run["surface"], mask)]:
                    a = f[12 * (h - 1) : 12 * h + 1, :, m]
                    if name == "final":
                        vector = np.average(a, axis=0, weights=[0.5] + [1] * 11 + [0.5])
                        row[key + "_along"] = axis @ vector.mean(-1)
                        row[key + "_cross_abs"] = np.abs(normal @ vector).mean()
                    row[key + "_" + name + "_ends"] = speed(a[::12]).mean()
                    row[key + "_" + name] = np.average(
                        speed(a), axis=0, weights=[0.5] + [1] * 11 + [0.5]
                    ).mean()
            out.append(row)
    df = pd.DataFrame(out)
    for k in runs:
        np.testing.assert_allclose(df[k + "_projection"], df[k + "_mass_ends"], atol=0.0002, rtol=0)
    return df


def observations(key, directory=Path(".")):
    cols = ["reference_timestamp", "dkl010z0", "fkl010z0"]
    obs = pd.read_csv(directory / (key.lower() + ".csv"), sep=";", usecols=cols, encoding="latin1")
    obs = obs[obs.reference_timestamp.str.match(r"0[23]\.05\.2022 ")]
    obs = obs.set_index(pd.to_datetime(obs.reference_timestamp, format="%d.%m.%Y %H:%M"))
    obs = obs.loc[pd.date_range(START, periods=247, freq="10min")[1:]]
    a = np.deg2rad(obs.dkl010z0.values)
    speed_obs = obs.fkl010z0.values
    assert np.isfinite(speed_obs).all()
    wind = -speed_obs[:, None] * np.stack([np.sin(a), np.cos(a)], axis=1)
    return speed_obs.reshape(41, 6).mean(axis=1), wind.reshape(41, 6, 2).mean(axis=1)


def verify(d, surf, runs, context, crs):
    tr = Transformer.from_crs(2056, crs, always_xy=True)
    c = np.load(context)
    stations = []
    h = np.arange(1, 42)
    for site in SITES:
        index = list(c["ids"]).index(site)
        x, y = tr.transform(c["x"][index], c["y"][index])
        j, i = [np.argmin(abs(d["axis"] - k)) for k in [y, x]]
        obs = c["obs"][1:42, index]
        assert np.isfinite(obs).all()
        table = dict(
            station=site,
            hour=h,
            end_utc=START + pd.to_timedelta(h, unit="h"),
            daytime=((h - 1) % 24 >= 9) & ((h - 1) % 24 < 17),
            mast_m=c["height_above_ground"][index],
            station_asl=c["station_elevation"][index],
            grid_asl=d["terrain"][j, i],
            x_m=x,
            y_m=y,
            unblended=max(abs(x), abs(y)) <= 8000,
        )
        vector = None
        if site in ("SRS", "DAV", "WFJ"):
            recorded, vector = observations(site)
            print(site, "OGD hourly vs SEK max difference", abs(recorded - obs).max())
            assert abs(recorded - obs).max() < 0.16
            obs = recorded
            table["obs_from_deg"] = bearing(vector)
        table["obs"] = obs
        for name, f in [("rea10", surf)] + [(k, r["surface"]) for k, r in runs.items()]:
            a = f[:, :, j, i]
            n = (len(a) - 1) // 41
            table[name] = hour(speed(a), n)
            if vector is not None:
                avg = hour(a, n)
                table[name + "_from_deg"] = bearing(avg)
                table[name + "_vector_error"] = np.linalg.norm(avg - vector, axis=1)
        stations.append(pd.DataFrame(table))
    return pd.concat(stations, ignore_index=True)


def metrics(stations, models=("rea10", "off", "stock", "sync")):
    out = []
    for site, all_rows in stations.groupby("station"):
        for when, mask in [
            ("all", all_rows.hour > 0),
            ("09-17", all_rows.daytime),
            ("other", ~all_rows.daytime),
        ]:
            sample = all_rows[mask]
            for name in models:
                delta = sample[name] - sample.obs
                out.append(
                    dict(
                        station=site,
                        window=when,
                        model=name,
                        n=len(delta),
                        observed=sample.obs.mean(),
                        speed=sample[name].mean(),
                        bias=delta.mean(),
                        mae=abs(delta).mean(),
                        rmse=np.sqrt(np.mean(delta**2)),
                        vector_error=sample[name + "_vector_error"].mean(),
                    )
                )
    return pd.DataFrame(out)


def main(dest, original, context, core):
    dest.mkdir(exist_ok=True)
    d = dict(np.load("native.npz"))
    surf = np.load("surface.npz")["uv"]
    off, sync, stock = [fields(n) for n in (6011554, 6011555, 6011556)]
    runs = dict(off=off, sync=sync, stock=stock)
    for k, r in runs.items():
        assert str(r["mode"]) == "valley-" + k
        print(k, "conservation", r["residual"].max(), "max 10 m speed", speed(r["surface"]).max())
        assert r["uv"].shape == (42, 4, 2, 85, 85)
        print(
            "max absolute hourly state vs projected component",
            abs(r["model"][::12] - r["uv"][:, 3]).max(),
        )
    for f in ["uv", "model", "surface"]:
        print(f, "stock difference", abs(stock[f] - off[f]).max())
        np.testing.assert_array_equal(stock[f], off[f])
    np.testing.assert_array_equal(sync["uv"][:, 0], off["uv"][:, 0])
    with np.load(original) as old:
        s = hour(speed(off["surface"]), 12)[np.array(WINDOWS) - 1]
        print("original snapshot error", abs(s - old["speed"]).max())
        np.testing.assert_allclose(s, old["speed"], atol=2e-5)
    with np.load(core) as a:
        crs = str(a["crs"])
        for i, key in enumerate(["u10", "v10"]):
            np.testing.assert_allclose(off["surface"][:, i, 60:101, 60:101], a[key], atol=2e-5)
    mask = corridor(d)
    tpi = relief(d["terrain"])
    print("4 km relief", tpi[POINT], tpi[mask].min(), tpi[mask].max())
    adjacent = maximum_filter(tpi, footprint=[[0, 1, 0], [1, 1, 1], [0, 1, 0]])
    # Both sides of every staggered face reach the -0.5 bound here.
    saturated = mask & (adjacent < -100)
    assert saturated[POINT] and saturated.sum() == 490
    print("Fully capped", saturated.sum())
    masks = {"corridor": mask, "capped": saturated}
    for name, pos in [("point", POINT), ("MMSAS", (111, 84)), ("DAV", (56, 99))]:
        m = np.zeros_like(mask)
        m[pos] = True
        masks[name] = m
    stage = traces(d, surf, runs, masks)
    # Undo only the uniform last multiplication at fully saturated locations.
    ix = stage.region.isin(["capped", "point", "MMSAS", "DAV"])
    assert all(adjacent[masks[k]].max() < -100 for k in ["point", "MMSAS", "DAV"])
    stage.loc[ix, "off_directional_only"] = 2 * stage.loc[ix, "off_shelter"]
    station = verify(d, surf, runs, context, crs)
    for key, a in [("Wind-stages", stage), ("Stations", station), ("Scores", metrics(station))]:
        a.to_csv(dest / (key + ".csv"), index=False, float_format="%.6f")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
