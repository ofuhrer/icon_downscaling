"""Local checks on the two historical pilot cases, using exact transferred inputs."""

from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np
import pandas as pd

from .analysis import field
from .audit import inspect
from .first_day import sector
from .operational import locate
from .produce import digest


def storm(source, raw, posterior):
    with (
        np.load(source / "hybrid/withhold-166ea2d-986/grid.npz") as g,
        np.load(raw / "20200211.npz") as p,
        np.load(raw / "20200211-sx.npz") as sx,
        np.load(posterior / "check.npz") as check,
    ):
        np.testing.assert_array_equal(check["ids"], p["ids"])
        changed = sector(g) != sector(p)[1, len(p["ids"]) :].reshape(265, 370)
        change = changed.repeat(4, 0).repeat(4, 1)
        terrain = g["NWP_SX_500M_10M"] != sx["sx"][1]
        if (terrain & ~change).any():
            raise ValueError("exposure change without sector change")
        diff = abs(check["ref"] - check["rec"])
        print("sector changes (parents)", changed.sum())
        for label, mask in [("unchanged exposure", ~terrain), ("changed exposure", terrain)]:
            d = diff[mask]
            print(label, len(d), d.mean(), d.max(), (d > 0.01).sum(), (d > 0.1).sum())
        iy, ix = np.unravel_index(diff.argmax(), diff.shape)
        print("largest difference", g["x"][ix], g["y"][iy], terrain[iy, ix])


def sites(source, target, x, y, speed, rea):
    m = pd.read_csv(source / "hybrid/installations.csv")
    obs = pd.read_csv(next((source / "hybrid").glob("smn_corrected*010h0*.csv")), nrows=3)
    np.testing.assert_array_equal(obs.datetime[1:], [200501010100, 200501010200])
    with np.load(source / "sek2020/annual-target.npz") as t:
        ids = t["ids"][t["smn"].astype(bool)]
    if set(target["context"]) & set(ids):
        raise ValueError("conditioning leak")
    m = m[
        m.nat_abbr.isin(ids)
        & m.nat_abbr.isin(obs.columns)
        & m.smn
        & (m.since_date < "2005-01-01")
        & (m.till_date.fillna("2099") > "2005-01-01")
        & m.height_ag.between(6, 15)
        & m.e_coord.notna()
        & m.n_coord.notna()
    ]
    if not m.nat_abbr.is_unique:
        raise ValueError("ambiguous installations")
    # Retain reported calm observations for verification.
    values = obs.iloc[1:][m.nat_abbr].to_numpy(dtype=float)
    use = np.isfinite(values) & (values >= 0) & (values <= 75)
    j, dy = locate(y, m.n_coord.to_numpy())
    i, dx = locate(x, m.e_coord.to_numpy())
    use &= (dy >= 0) & (dx >= 0) & (target["support"][j, i] == 1)
    print("reporting holdouts", list(m.nat_abbr[use.any(0)]), "pairs", use.sum())
    if not use.any():
        return
    ml = target["speed_m_s"][:, j, i]
    background = rea[:, j // 4, i // 4]
    for key, v in dict(
        GP=ml, REA=background, cheap=0.75 * ml + 0.25 * background, hybrid=speed[:, j, i]
    ).items():
        err = (v - values)[use]
        print(key, "MAE, bias", abs(err).mean(), err.mean())


def early(source, raw, posterior, product):
    meta, _ = inspect(product)
    path = posterior / "swiss.npz"
    if (
        meta.get("forcing") != "direct"
        or meta["kind"] != "historical_mlwind"
        or meta["first_hour"] != 1
        or meta["hours"] != 2
        or meta["inputs"][4] != digest(path)
    ):
        raise ValueError("wrong block or posterior")
    with nc.Dataset(product) as f, np.load(path) as target, np.load(raw / "20050101.npz") as p:
        x, y = field(f["x"]), field(f["y"])
        np.testing.assert_array_equal(x, np.arange(2474125, 2844000, 250))
        np.testing.assert_array_equal(y, np.arange(1059125, 1324000, 250))
        np.testing.assert_array_equal(field(f["station_support"]), target["support"])
        np.testing.assert_array_equal(meta["context_count"], target["context_count"])
        np.testing.assert_array_equal(target["context"], p["ids"])
        np.testing.assert_array_equal(meta["lag_fill"], [1, 0])
        if f.epsg != 2056 or meta["inputs"][0] != str(target["domain_sha256"]):
            raise ValueError("domain")
        speed, u, v = [field(f[k]) for k in ("speed", "u", "v")]
        if (
            speed.min() < 0
            or (np.hypot(u, v) > speed + 2e-5).any()
            or np.array_equal(speed[0], speed[1])
        ):
            raise ValueError("inconsistent or frozen wind")
        print(
            "counts",
            meta["context_count"],
            "lag",
            meta["lag_fill"],
            "bytes",
            product.stat().st_size,
        )
        print(
            "mean, range, change, max residual",
            speed.mean((1, 2)),
            speed.min(),
            speed.max(),
            np.abs(speed[0] - speed[1]).mean(),
            field(f["max_flux_error"]).max(),
        )
        rea = np.hypot(p["NWP_U_10M_AV"], p["NWP_V_10M_AV"])[:2, len(p["ids"]) :].reshape(
            2, 265, 370
        )
        sites(source, target, x, y, speed, rea)


if __name__ == "__main__":
    inputs = [Path(arg) for arg in sys.argv[1:]]
    storm(*inputs[:3])
    if len(inputs) > 3:
        early(*inputs)
