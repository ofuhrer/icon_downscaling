"""Independent station checks for the first two UTC days of the archive."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd
from pyproj import Transformer

from .produce import digest
from .score_directions import observed, angle_error
from .replay import save

END = pd.date_range("2005-01-01 01:00", periods=48, freq="h")


def sample(rows, end):
    if not rows.dkl010z0.isna().any():
        return observed(rows, end)
    if not (
        rows.time.tolist() == pd.date_range(end=end, periods=6, freq="10min").tolist()
        and rows.meas_site.nunique() == 1
        and rows.dq.ge(4).all()
        and rows.fkl010z0.between(0, 100).all()
    ):
        raise ValueError("missing speed or duplicate time")
    return np.array([rows.fkl010z0.mean(), np.nan, np.nan])


def observations(root, short, full):
    m = pd.read_csv(root / "hybrid/installations.csv")
    y = pd.read_csv(next((root / "hybrid").glob("smn_corrected*010h0*.csv")), nrows=49).iloc[1:]
    np.testing.assert_array_equal(pd.to_datetime(y.datetime.astype(str), format="%Y%m%d%H%M"), END)
    if not y.param_short.eq("fkl010h0").all():
        raise ValueError("wrong hourly parameter")
    with np.load(root / "sek2020/annual-target.npz") as t:
        excluded = t["ids"]
        smn = t["ids"][t["smn"].astype(bool)]
    m = m[
        m.nat_abbr.isin(smn)
        & m.nat_abbr.isin(y.columns)
        & m.smn
        & (m.since_date < "2005-01-01")
        & (m.till_date.fillna("2099") > "2005-01-03")
        & m.height_ag.between(6, 15)
        & m.e_coord.notna()
        & m.n_coord.notna()
    ].set_index("nat_abbr", verify_integrity=True)
    m = m.loc[y[m.index].notna().any().to_numpy()]
    ids = m.index.to_numpy(dtype=str)
    hourly = y[ids].to_numpy(dtype=float)
    if not ((hourly >= 0) & (hourly <= 75)).all():
        raise ValueError("incomplete corrected series")
    pair = []
    for folder in [short, full]:
        (path,) = folder.glob("*.csv")
        if (folder / "samples.sha256").read_text().split() != [digest(path), path.name]:
            raise ValueError("bad sample digest")
        a = pd.read_csv(path, sep=";", dtype={"dkl010z0": float, "dq.1": float}).rename(
            columns={"station": "meas_site"}
        )
        a["time"] = pd.to_datetime(a.termin.astype(str), format="%Y%m%d%H%M%S")
        pair.append(a.sort_values(["nat_abbr", "time"]).reset_index(drop=True))
    pilot, data = pair
    pd.testing.assert_frame_equal(pilot, data[data.time <= END[1]].reset_index(drop=True))
    meta = (
        data[["nat_abbr", "latitude", "longitude", "meas_site"]]
        .drop_duplicates()
        .set_index("nat_abbr", verify_integrity=True)
    )
    np.testing.assert_array_equal(meta.index, ids)
    if len(data) != 6 * len(END) * len(ids) or not meta.meas_site.is_unique:
        raise ValueError("unexpected sampling")
    de, dn = Transformer.from_crs(4326, 2056, always_xy=True).transform(
        meta.longitude, meta.latitude
    )
    e, n = m.e_coord.to_numpy(), m.n_coord.to_numpy()
    ar = np.empty((48, len(ids), 3))
    for j, key in enumerate(ids):
        station = data[data.nat_abbr == key]
        for h, end in enumerate(END):
            ar[h, j] = sample(station[station.time.dt.ceil("h") == end], end)
        d = ar[:, j, 0] - hourly[:, j]
        print(
            key,
            "height",
            m.height_ag.iloc[j],
            "metadata offset m",
            np.hypot(de[j] - e[j], dn[j] - n[j]),
            "scalar minus corrected mean/maxabs/count >0.051",
            d.mean(),
            abs(d).max(),
            (abs(d) > 0.051).sum(),
        )
    save(
        Path("coords.npz"),
        ids=ids,
        excluded=excluded,
        e=np.stack([e, de]),
        n=np.stack([n, dn]),
        ending_utc=END.to_numpy(dtype="datetime64[s]"),
    )
    save(
        Path("observed.npz"),
        ids=ids,
        ending_utc=END.to_numpy(dtype="datetime64[s]"),
        hourly=hourly,
        measured=ar,
        ground=(m.height_ag.eq(10) & m.height_on_roof.eq(0)).to_numpy(),
        coords_sha=digest(Path("coords.npz")),
    )


def scores(observations, path):
    with np.load(observations) as o, np.load(path) as a:
        for key in ["ids", "ending_utc", "coords_sha"]:
            np.testing.assert_array_equal(o[key], a[key])
        speed, u, v = np.moveaxis(o["measured"], -1, 0)
        for k, which in enumerate(["mast", "DWH"]):
            models = {name: a[name][:, k] for name in ("rea", "gp", "hybrid") if name in a}
            models["cheap"] = 0.75 * models["gp"] + 0.25 * models["rea"]
            print(which, "method order", *models)
            for name, mask in [
                ("all", np.ones(len(o["ids"]), bool)),
                ("ground", o["ground"]),
                *((s, o["ids"] == s) for s in o["ids"]),
            ]:
                if k and name != "all":
                    continue
                for label, reference in [("corrected", o["hourly"]), ("six", speed)]:
                    errs = np.stack([(arr - reference)[:, mask] for arr in models.values()])
                    print(
                        name,
                        label,
                        errs[0].size,
                        "mae",
                        np.round(abs(errs).mean((1, 2)), 4),
                        "bias",
                        np.round(errs.mean((1, 2)), 4),
                    )
                common = np.hypot(u, v) > 1e-6
                for label in ["rea", "hybrid"]:
                    if label in a:
                        common &= np.hypot(a[label + "_u"][:, k], a[label + "_v"][:, k]) > 1e-6
                for label in ["rea", "hybrid"]:
                    if label not in a:
                        continue
                    x, y = (a[label + "_" + c][:, k] for c in "uv")
                    distance = np.hypot(x - u, y - v)[:, mask]
                    print(
                        name,
                        label,
                        "mean vector error",
                        np.isfinite(distance).sum(),
                        np.nanmean(distance),
                    )
                    for threshold in (1, 2.5):
                        use = mask[None, :] & (speed >= threshold) & common
                        if use.any():
                            print(
                                "angle",
                                threshold,
                                use.sum(),
                                angle_error(x[use], y[use], u[use], v[use]).mean(),
                            )


if __name__ == "__main__":
    {"prepare": observations, "score": scores}[sys.argv[1]](*map(Path, sys.argv[2:]))
