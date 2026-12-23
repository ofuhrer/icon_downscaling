"""Build matched hourly events from SLF IMIS, 2020 fields and withheld GP predictions."""

from pathlib import Path
import sys
import os
import numpy as np
import pandas as pd
from pyproj import Proj
from scipy.spatial import cKDTree
from geometry import stations

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from preprocessing.hicarprep.rotation import hicar_grid_rotation, grid_to_earth_wind  # noqa: E402

OUT = Path(os.environ["OUT"])
S = stations()
P = pd.read_csv("points.csv")
SITES = P[P.offset == 0].copy().set_index("id")
SITES["pos"] = SITES.index.map(dict(zip(P.id[P.offset == 0], P.index[P.offset == 0])))
CONV = pd.Series(Proj("EPSG:2056").get_factors(S.lon, S.lat).meridian_convergence, index=S.index)
T = pd.date_range("2020-01-01 01:00", periods=8784, freq="h", tz="UTC")


def wrap(d):
    return (d + 180) % 360 - 180


def read_obs():
    data = {}
    for p in sorted(Path("obs").glob("*.csv")):
        d = (
            pd.read_csv(p, parse_dates=["measure_date"])
            .drop_duplicates("measure_date")
            .set_index("measure_date")
        )
        if d.empty or "DW_30MIN_MEAN" not in d:
            continue
        z = d.reindex(pd.date_range("2020-01-01 00:30", periods=17568, freq="30min", tz="UTC"))
        sp = z.VW_30MIN_MEAN
        dr = z.DW_30MIN_MEAN
        stuck = ((sp == sp.shift()) & (dr == dr.shift())).rolling(5).sum().eq(5)
        frozen = stuck[::-1].rolling(6, min_periods=1).max()[::-1].astype(bool)
        w = sp.where(sp.between(0, 65) & ~frozen)
        u = w * np.exp(1j * np.deg2rad(dr.where(dr.between(0, 360))))

        def hourly(x):
            return x.to_numpy().reshape(-1, 2).mean(axis=1)

        if np.isfinite(hourly(w)).sum() < 100:
            continue
        data[p.stem] = pd.DataFrame(
            dict(
                O=hourly(w),
                od=hourly(u),
                ta=hourly(z.TA_30MIN_MEAN),
                snow=hourly(z.HS) if "HS" in z else np.nan,
            ),
            index=T,
        )
    return data


def reference(data, crest):
    # Complex numbers encode the direction FROM clockwise from true north.
    q = S.loc[crest]
    dx, dy = S.x - q.x, S.y - q.y
    dist = np.hypot(dx, dy)
    near = dist[
        dist.between(5000, 50000) & (S.station_type == "WIND") & S.index.isin(data)
    ].sort_values()
    if len(near) < 3:
        return None
    keys = near.index
    bearings = np.degrees(np.arctan2(dx[keys], dy[keys])) + CONV[crest]
    w = np.stack([data[k].od.to_numpy() for k in keys], axis=1)
    valid = (abs(w) >= 1) & np.isfinite(w)
    unit = np.divide(w, abs(w), out=np.zeros_like(w), where=valid)
    seed = unit[:, :8].sum(1)
    # Nearest 3 valid masts in the upstream cone. No local speed enters selection.
    up = (abs(wrap(bearings.to_numpy()[None, :] - np.angle(seed, deg=True)[:, None])) <= 60) & valid
    up &= up.cumsum(1) <= 3
    ref = np.where(up, w, 0).sum(1)
    mag = np.where(up, abs(w), 0).sum(1)
    count = up.sum(1)
    strength = mag / np.maximum(count, 1)
    coherence = abs(ref) / np.maximum(mag, 0.1)
    direction = np.angle(ref, deg=True) % 360
    good = (
        (count >= 2)
        & (strength >= 3)
        & (coherence >= 0.8)
        & (abs(seed) >= 0.5 * valid[:, :8].sum(1))
        & (abs(wrap(direction - np.angle(seed, deg=True))) <= 30)
    )
    return pd.DataFrame(
        dict(
            direction=direction,
            ref=strength,
            good=good,
            coherence=coherence,
            km=(up @ near.to_numpy()) / np.maximum(count, 1) / 1000,
        ),
        index=T,
    )


def sample_models(data):
    g = np.load("../sek2020/grid.npz")
    # Same grid rotation as the campaign station validation.
    sine, cosine = hicar_grid_rotation(g["lat"], g["lon"], dx_m=200)
    sn = sine.ravel()[P.Hflat]
    cs = cosine.ravel()[P.Hflat]
    arrays = {}
    for j in range(1, 13):
        f = np.load(f"month{j:02}.npz")
        for k in f.files:
            arrays.setdefault(k, []).append(f[k])
    ar = {k: np.concatenate(v) for k, v in arrays.items()}
    assert np.array_equal(ar["t"], np.arange(1, 8785))
    for k in "HMR":
        atlas = np.load("../sek2020/atlas" + k + ".npz")["annual"]
        assert np.allclose(
            ar[k].mean(0, dtype=float), atlas[0, P.H if k == "H" else P.M], atol=1e-5
        )
    targets = np.load("../sek2020/annual-target.npz")
    inputs = np.load("../sek2020/annual-context.npz")
    blind = np.load("blind-prod.npz")
    assert np.array_equal(blind["t"], ar["t"])
    ids = np.r_[inputs["context"], inputs["ids"]]
    coords = np.column_stack([inputs["TOPO_EASTING"][0], inputs["TOPO_NORTHING"][0]])
    d, ii = cKDTree(coords).query(SITES[["x", "y"]])
    SITES["sid"] = ids[ii]
    SITES["sep"] = d
    SITES["role"] = np.where(d > 75, "unmatched", np.where(ii < 685, "context", "test"))
    for name, frame in data.items():
        loc = SITES.loc[name]
        j = int(loc.pos)
        for k in "HMR":
            frame[k] = ar[k][:, j]
        u, v = grid_to_earth_wind(
            ar["HU"][:, j], ar["HV"][:, j], np.full(len(T), sn[j]), np.full(len(T), cs[j])
        )
        frame["hd"] = -v - 1j * u
        frame["rd"] = -ar["RV"][:, j] - 1j * ar["RU"][:, j]
        frame["B"] = np.nan
        if loc.role != "unmatched" and loc.sid in blind["ids"]:
            frame["B"] = blind["pred"][:, list(blind["ids"]).index(loc.sid)]
        if loc.role == "test":
            idx = list(targets["ids"]).index(loc.sid)
            assert frame.O.corr(pd.Series(targets["obs"][:, idx], index=T)) > 0.98, name
    SITES.join(S[["label", "station_type", "elevation"]]).loc[list(data)].to_csv(
        OUT / "sites.csv", float_format="%.2f"
    )
    return ar


def covered(points):
    """Do not substitute distant pixels across the Swiss mask boundary."""
    return (points.Hdist <= 150) & (points.Mdist <= 180)


def pairs(data):
    inside = sorted(set(data) & set(SITES.index[covered(SITES)]))
    for key in inside:
        if S.station_type[key] != "WIND" or SITES.relief[key] < 150:
            continue
        dx, dy = S.x - S.x[key], S.y - S.y[key]
        for other in inside:
            if S.station_type[other] == "WIND":
                continue
            distance = np.hypot(dx[other], dy[other])
            if not 300 <= distance <= 1800 or S.elevation[key] - S.elevation[other] < 100:
                continue
            az = np.degrees(np.arctan2(dx[other], dy[other])) % 360
            angle = SITES.axis[key]
            mis = abs(wrap(az - angle))
            if mis > 90:
                angle = (angle + 180) % 360
                mis = 180 - mis
            if mis <= 50:
                yield key, other, angle + CONV[key], distance, mis


def compare(data, ar):
    allpairs = []
    sections = []
    for c, flank, angle, dist, mis in pairs(data):
        ref = reference(data, c)
        if ref is None:
            continue
        x = data[c]
        y = data[flank]
        keep = ref.good & x.O.notna() & y.O.notna()
        a = abs(wrap(ref.direction - angle))
        b = abs(
            wrap(
                ref.direction
                - (np.degrees(np.arctan2(S.x[flank] - S.x[c], S.y[flank] - S.y[c])) + CONV[c])
            )
        )
        ref["angle"] = a
        ref["sector"] = np.select(
            [(a <= 35) & (b <= 70), (a >= 145) & (b >= 110), abs(a - 90) <= 20],
            ["windward", "lee", "along"],
            default="oblique",
        )
        ref["ridge"] = c
        ref["flank"] = flank
        ref["distance"] = dist
        ref["offaxis"] = mis
        ref["axis"] = angle % 360
        ref["dz"] = S.elevation[c] - S.elevation[flank]
        ref["theta"] = x.ta - y.ta + ref.dz * 0.0098
        ref["snow"] = y.snow
        for k in "OHMRB":
            ref[k + "c"] = x[k]
            ref[k + "s"] = y[k]
        for k in "ohr":
            # Positive means transport in the direction of the incoming cross-ridge wind.
            for suffix, v in [("c", x), ("s", y)]:
                ref[k + suffix] = np.real(v[k + "d"] * np.exp(-1j * np.deg2rad(angle))) * np.where(
                    a <= 90, 1, -1
                )
        ref = ref[keep].copy()
        ref["hour"] = np.flatnonzero(keep)
        ref["pair"] = c + "-" + flank
        allpairs.append(ref)
        inds = P[P.id == c].sort_values("offset")
        if not covered(inds).all():
            continue
        if abs(wrap(angle - SITES.axis[c])) > 90:
            inds = inds.iloc[::-1]
        for sect in ["windward", "lee", "oblique", "along"]:
            sel = ref[ref.sector == sect]
            if len(sel) == 0:
                continue
            order = inds if sect != "windward" else inds.iloc[::-1]
            for k in "HMR":
                v = ar[k][np.ix_(sel.hour.to_numpy(), order.index.to_numpy())]
                for off, avg in zip(np.arange(-2000, 2001, 250), v.mean(axis=0, dtype=float)):
                    sections.append(
                        dict(
                            pair=c + "-" + flank,
                            role=sect,
                            model=k,
                            n=len(sel),
                            offset=off,
                            speed=avg,
                        )
                    )
    pd.DataFrame(sections).to_csv(OUT / "profiles.csv", index=False)
    return pd.concat(allpairs)


if __name__ == "__main__":
    data = read_obs()
    print(len(data), "sites", list(pairs(data)), flush=True)
    ar = sample_models(data)
    d = compare(data, ar)
    print(pd.crosstab(d.pair, d.sector))
    d.to_pickle("matches.pkl")
    import pickle

    with open("obs2020.pkl", "wb") as f:
        pickle.dump(data, f)
