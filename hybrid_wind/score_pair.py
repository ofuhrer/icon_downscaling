"""Score the one-hour Swiss development case. Never read the operational predictions."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from .withhold import HOUR
from .produce import digest


def spatial_difference(e, n, observed, candidate, control):
    """One-hour sensitivity to site sampling in 50 km blocks, conditional on the weather."""
    coords = np.floor(np.column_stack([e, n]) / 50000).astype(int)
    blocks, idx = np.unique(coords, axis=0, return_inverse=True)
    idx = idx.ravel()
    if len(blocks) < 2:
        raise ValueError("insufficient blocks")
    diff = abs(candidate - observed) - abs(control - observed)
    numer = np.bincount(idx, weights=diff)
    denom = np.bincount(idx)
    sample = np.random.default_rng(2020).integers(len(blocks), size=(5000, len(blocks)))
    ratio = numer[sample].sum(1) / denom[sample].sum(1)
    return dict(
        blocks=len(blocks),
        sites_better=int((diff < 0).sum()),
        mae_change=float(diff.mean()),
        low=float(np.quantile(ratio, 0.025)),
        high=float(np.quantile(ratio, 0.975)),
    )


def score(source, withheld, comparison, lv95=None):
    a = np.load(source / "annual-target.npz")
    grid = np.load(source / "grid.npz")
    post = np.load(source / "annual-prod.npz")
    features = np.load(source / "annual-context.npz")
    p = np.load(comparison)
    ml = np.load(withheld)
    if p["target_sha256"] != digest(withheld):
        raise ValueError("unmatched withheld input")
    for ids in (p["excluded"], grid["sites"], post["ids"], ml["excluded"], features["ids"]):
        np.testing.assert_array_equal(a["ids"], ids)
    np.testing.assert_array_equal(ml["context"], features["context"])
    assert not set(a["ids"]) & set(ml["context"])
    i = HOUR - 1
    assert a["t"][i] == post["t"][i] == p["hour"] == ml["hour"] == HOUR
    mask = (a["smn"] | a["spn"]).astype(bool)
    assert mask.sum() == 48
    e, n = grid["sx"][mask], grid["sy"][mask]
    tree = cKDTree(np.column_stack((p["e"].ravel(), p["n"].ravel())))
    distance, j = tree.query(np.column_stack((e, n)))
    assert distance.max() < 181 and (p["support"].ravel()[j] == 1).all()
    obs = a["obs"][i, mask]
    assert np.isfinite(obs).all()
    topo = features["TOPO_TPI_2000M"][0, -len(mask) :][mask]
    sites = pd.DataFrame(
        dict(
            site=a["ids"][mask],
            network=np.where(a["smn"][mask], "SMN", "SPN"),
            distance=distance,
            tpi=topo,
            obs=obs,
        )
    )
    raw = a["rea"][i, mask]
    point = post["pred"][i, mask]
    hicar = np.load(source / "annualH.npz")["station"][i, 0, mask]
    cell = p["ml"].ravel()[j]
    diag = p["comp_diagnostic"].ravel()[j]
    # Trace both nearest-neighbour steps. Compare an unprojected surface
    # blend at the station with and without the intervening grid change.
    from .operational import locate

    x, y = ml["x"], ml["y"]
    sx, _ = locate(x, e)
    sy, _ = locate(y, n)
    gx, _ = locate(x, p["e"].ravel()[j])
    gy, _ = locate(y, p["n"].ravel()[j])
    native = ml["speed"][sy, sx]
    np.testing.assert_array_equal(ml["speed"][gy, gx], cell)
    sites["changed_cell"] = (sx != gx) | (sy != gy)
    sites["native_offset_m"] = np.hypot(e - x[sx], n - y[sy])
    sites["mapped_offset_m"] = np.hypot(e - x[gx], n - y[gy])
    methods = dict(
        rea=raw,
        hicar=hicar,
        station_gp=point,
        cheap=0.75 * point + 0.25 * raw,
        native_gp=native,
        native_cheap=0.75 * native + 0.25 * raw,
        native_blend=0.75 * native + 0.25 * diag,
        cell_gp=cell,
        cell_cheap=0.75 * cell + 0.25 * raw,
        diagnostic=diag,
        blend=0.75 * cell + 0.25 * diag,
        hybrid=p["hybrid_speed"].ravel()[j],
        compensated=p["comp_speed"].ravel()[j],
    )
    candidates = ["hybrid", "compensated"]
    if lv95 is not None:
        with np.load(lv95) as z:
            if z["hour"] != HOUR or z["target_sha256"] != digest(withheld):
                raise ValueError("wrong native GP target or date")
            for key in ["x", "y", "excluded"]:
                np.testing.assert_array_equal(z[key], ml[key])
            np.testing.assert_array_equal(z["ml"], ml["speed"])
            np.testing.assert_array_equal(z["support"][sy, sx], np.ones(len(sx)))
            for name in ("diagnostic", "hybrid"):
                speed, u, v = [z[name + "_" + k] for k in ("speed", "u", "v")]
                if (
                    not 0 <= z[name + "_max_flux_error"] <= 1e-8
                    or not all(
                        np.isfinite(a).all() and a.shape == (len(y), len(x)) for a in (speed, u, v)
                    )
                    or (speed + 2e-5 < np.hypot(u, v)).any()
                ):
                    raise ValueError("invalid native analysis")
                methods["lv95_" + name] = speed[sy, sx]
                sites["lv95_" + name + "_u"] = u[sy, sx]
                sites["lv95_" + name + "_v"] = v[sy, sx]
            methods["lv95_blend"] = 0.75 * native + 0.25 * methods["lv95_diagnostic"]
        candidates.append("lv95_hybrid")
    rows = []
    for name, values in methods.items():
        if not np.isfinite(values).all() or values.min() < 0:
            raise ValueError(name)
        sites[name] = values
        for group, sel in [
            ("all", np.ones(len(e), bool)),
            ("TPI>50", topo > 50),
            ("TPI<-50", topo < -50),
        ]:
            d = values[sel] - obs[sel]
            rows.append(
                dict(
                    method=name,
                    group=group,
                    sites=len(d),
                    mae=abs(d).mean(),
                    bias=d.mean(),
                    rmse=np.sqrt(np.mean(d * d)),
                )
            )
    print(
        "changed cells",
        sites.changed_cell.sum(),
        "absolute speed change",
        abs(cell - native).mean(),
    )
    stats = pd.DataFrame(rows)
    print(stats.pivot(index="method", columns="group", values="mae").round(3))
    print("hour", HOUR, "above 8", (obs > 8).sum(), "max station offset", distance.max())
    print(
        "closure",
        p["hybrid_max_flux_error"],
        p["comp_max_flux_error"],
        "max delta W",
        p["comp_dw_peak"],
    )
    sensitivity = []
    for name in candidates:
        controls = ["station_gp", "cheap", "cell_cheap", "diagnostic", "hicar"]
        if name == "lv95_hybrid":
            controls.extend(
                ["native_gp", "native_cheap", "lv95_diagnostic", "lv95_blend", "hybrid"]
            )
        for reference in controls:
            sensitivity.append(
                dict(
                    method=name,
                    reference=reference,
                    **spatial_difference(e, n, obs, methods[name], methods[reference]),
                )
            )
    pd.DataFrame(sensitivity).to_csv("sensitivity.csv", index=False, mode="x")
    sites.to_csv("stations.csv", index=False, mode="x")
    stats.to_csv("metrics.csv", index=False, mode="x")


if __name__ == "__main__":
    score(*(Path(k) for k in sys.argv[1:]))
