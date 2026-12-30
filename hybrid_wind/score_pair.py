"""Score the one-hour Swiss development case. Never read the operational predictions."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from .withhold import HOUR
from .produce import digest


def score(source, withheld, comparison):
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
    # One forecast per site. Report station and cell GP separately.
    methods = dict(
        rea=raw,
        hicar=hicar,
        station_gp=point,
        cheap=0.75 * point + 0.25 * raw,
        cell_gp=cell,
        diagnostic=diag,
        blend=0.75 * cell + 0.25 * diag,
        hybrid=p["hybrid_speed"].ravel()[j],
        compensated=p["comp_speed"].ravel()[j],
    )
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
    sites.to_csv("stations.csv", index=False, mode="x")
    stats.to_csv("metrics.csv", index=False, mode="x")


if __name__ == "__main__":
    score(*(Path(k) for k in sys.argv[1:]))
