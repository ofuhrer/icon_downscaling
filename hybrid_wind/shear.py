"""Isolate the effect of a neutral surface shear correction on raised terrain."""

from datetime import datetime, timedelta
from pathlib import Path
import sys
from time import monotonic

import numpy as np

from .block import DirectDomain
from .lv95 import lattice
from .produce import digest
from .replay import save
from .solver import Wind


def profile(agl, rise, roughness):
    """Scale a speed at z + rise toward that at z. Retain free-air wind aloft."""
    if (
        agl.ndim != 3
        or rise.shape != agl.shape[1:]
        or roughness.shape != rise.shape
        or not np.isfinite(agl).all()
        or not np.isfinite(rise).all()
        or not np.isfinite(roughness).all()
        or agl.min() <= 0
        or roughness.min() <= 0
    ):
        raise ValueError("invalid terrain or roughness")
    displacement = np.maximum(rise, 0)
    scale = np.empty_like(agl, dtype=float)
    for i, z in enumerate(agl):
        ratio = np.log1p(z / roughness) / np.log1p((z + displacement) / roughness)
        scale[i] = 1 + (ratio - 1) * np.exp(-np.maximum(z - 10, 0) / 100)
    return scale


# Previous engineering and withheld jobs. No delivered posterior enters this study.
CASES = {
    313: (
        6033253,
        6033154,
        "97ba3b2e9cb22a2cf6b2e18f4c00dd5ae34c312686adfe4cbb01d8102d137f07",
        "hybrid-2cfba01/withheld.npz",
        "f6df9e257d292c4bc1ee93a356604682b9f3223f71a96ed03f3b1f74fdd14ee9",
    ),
    986: (
        6033250,
        6033249,
        "3bda071fd5e084fa802c2af120703bc748f8db794814079fea99fd499aca72b9",
        None,
        "651ec805b790a28af539152dea0d6d1744fbbb48867f6b27d02bab91030a6424",
    ),
    4718: (
        6033265,
        6033254,
        "389fd8e3ef3b5008a07a8632081936933e180c8d5827f6721488713975a75fe2",
        None,
        "d05cef712ea0d1ea787dc739548b8161f0860aebe90267c9feef0dcd41750215",
    ),
}


def run(root, area, h):
    if area == "cha" and h != 313:
        raise ValueError("small pilot only for January")
    block, grid, grid_sha, ml_path, ml_sha = CASES[h]
    base = root / "hybrid" / f"block-{6033248 if area == 'cha' else block}"
    g = root / "hybrid" / f"withhold-{grid}" / "grid.npz"
    ml = root / (ml_path or f"hybrid-f1ea93f/{ml_sha}.npz")
    end = datetime(2020, 1, 1) + timedelta(hours=h)
    times = [end - timedelta(hours=1), end]
    paths = [base / t.strftime("%Y%m%dT%H%M%S.npz") for t in times]
    if any(not p.with_suffix(".npz.ready").exists() for p in [g, ml, *paths]):
        raise ValueError("unpublished inputs")
    if digest(g) != grid_sha or digest(ml) != ml_sha:
        raise ValueError("unexpected inputs")
    dom = DirectDomain(base / "domain.nc")
    with np.load(g) as grid_data, np.load(ml) as m:
        if m["hour"] != h or grid_data["hour"] != h or set(m["context"]) & set(m["excluded"]):
            raise ValueError("unmatched posterior")
        for source in [grid_data, m]:
            x, y, cut = lattice(source, area)
            np.testing.assert_array_equal(dom.x, x)
            np.testing.assert_array_equal(dom.y, y)
        z0 = grid_data["NWP_Z0"].astype(float).repeat(4, 0).repeat(4, 1)[cut]
        gp = m["speed"][cut]
        data = dict(
            x=x,
            y=y,
            hour=h,
            grid_sha=grid_sha,
            ml_sha=ml_sha,
            excluded=m["excluded"],
            static_sha=dom.digest,
            forcing_sha=[digest(p) for p in paths],
        )
    rise = dom.hhl[0] - dom.geom[0]
    scale = profile(dom.mesh.agl, rise, z0)
    states = [dom.load(p, t) for p, t in zip(paths, times)]
    data.update(rise=rise.astype("f4"), z0=z0.astype("f4"), gain=scale[0].astype("f4"))
    print("rise", rise.min(), rise.max(), "gain", scale.min(), scale.max(), flush=True)
    for label, pair in [
        ("base", states),
        ("shear", [Wind(w.u * scale, w.v * scale, w.w, w.rho) for w in states]),
    ]:
        raw = sum(np.hypot(*dom.mesh.at10(w)) for w in pair) / 2
        data[label + "_raw"] = raw.astype("f4")
        target = raw + dom.support * (gp - raw)
        for treatment, frac in [("diagnostic", 0), ("hybrid", 0.75)]:
            t0 = monotonic()
            out = dom.hour(*pair, target, frac, increments=True)
            if not 0 <= out["max_flux_error"] <= 1e-8:
                raise ValueError("flux residual")
            prefix = label + "_" + treatment
            for k, v in out.items():
                data[prefix + "_" + k] = v.astype("f4") if np.ndim(v) else v
            print(
                prefix,
                out["max_flux_error"],
                out["speed"].max(),
                out["speed"][64, 64],
                "seconds",
                monotonic() - t0,
                flush=True,
            )
    save(Path(f"shear-{h}.npz"), **data)


if __name__ == "__main__":
    for hour in sys.argv[3:]:
        run(Path(sys.argv[1]), sys.argv[2], int(hour))
