"""Pilot a direct REA-L wind reader on 14 January 2020, 00–01 UTC."""

from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
import os
import subprocess
import sys
from time import monotonic

import netCDF4 as nc
import numpy as np

from preprocessing.hicarprep.icon_atmosphere import (
    FULL_LEVEL_SPECS,
    HALF_LEVEL_SPECS,
    index_inventory,
    decode_values,
    read_grib_fields,
    normalized_uuid,
)
from preprocessing.hicarprep.remap import RBFWeights, grid_fingerprint
from preprocessing.hicarprep.pipeline import _remap_vertical_interfaces, read_coordinate
from preprocessing.hicarprep.rotation import earth_to_grid_wind
from preprocessing.hicarprep.vertical import (
    adjust_vertical_velocity,
    interpolate_interface_w_to_hfl,
)

DATE = datetime(2020, 1, 14)


def extract(weights):
    op = RBFWeights.read(weights)
    donors = np.unique(op.donor_index)
    with nc.Dataset(os.environ["ICON_EXTPAR"]) as f:
        uuid = normalized_uuid(f.uuidOfHGrid)
        lat, lon = [read_coordinate(f, k) for k in ["clat", "clon"]]
    if grid_fingerprint(lat, lon) != op.source_fingerprint:
        raise ValueError("source grid")
    ref = DATE.isoformat() + "Z"
    np.save("donors.npy", donors)
    for tag, specs, h in [("terrain", [HALF_LEVEL_SPECS[1]], 0)] + [
        (label + str(t), spec, t)
        for t in [0, 1]
        for label, spec in [("wind", FULL_LEVEL_SPECS[2:4]), ("vertical", [HALF_LEVEL_SPECS[0]])]
    ]:
        start = monotonic()
        request = Path(tag + ".mars")
        params = "/".join(str(sp.param_id) for sp in specs)
        request.write_text(
            f"retrieve,class=rd,stream=reanl,expver=r001,model=icon-rea-l-ch1,type=cf,date={DATE:%Y%m%d},time=0000,levtype=ml,levelist=1/to/{specs[0].levels},param={params},step={h}\n"
        )
        grib = Path(tag + ".grib")
        with Path(tag + ".log").open("w") as f:
            subprocess.run(
                ["fdb-read", str(request), str(grib)],
                check=True,
                stdout=f,
                stderr=subprocess.STDOUT,
            )
        inv, _ = index_inventory(
            read_grib_fields(grib),
            specs,
            (DATE + timedelta(hours=h)).isoformat() + "Z",
            expected_step=h,
            expected_reference_time=ref,
            expected_uuid=uuid,
        )
        for spec in specs:
            key = spec.name + ("" if tag == "terrain" else str(h))
            x = np.empty((spec.levels, len(donors)))
            for k in range(spec.levels):
                x[k] = decode_values(
                    inv[spec.name][spec.levels - k], spec, lat.size, range_support_indices=donors
                )[donors]
            np.save(key + ".npy", x)
        print(tag, len(donors), monotonic() - start, flush=True)


def interpolate(height, values, target, wind):
    """Vectorized per-column linear interpolation with buried-level exclusion."""
    z = (height[1:] + height[:-1]) * 0.5 if wind else height
    if wind:
        surface = target[0]
        # The supplied first plane for horizontal winds is the surface, followed by HFL.
        target = target[1:]
        buried = (z <= surface) & (surface > height[0] + 1.0)
        first = buried.sum(0)
    else:
        first = np.zeros(z.shape[1:], dtype=int)
    if first.max() >= len(z) - 1 or np.any(target[-1] > z[-1]):
        raise ValueError("vertical coverage")

    def get(a, i):
        return np.take_along_axis(a, i[None], axis=0)[0]

    lo = first.copy()
    if wind:
        bounds = np.where(buried, np.nan, values)
        lower = np.nanmin(bounds, axis=0)
        upper = np.nanmax(bounds, axis=0)
    else:
        lower = values.min(0)
        upper = values.max(0)
    out = np.empty_like(target, dtype=float)
    for k, h in enumerate(target):
        while True:
            advance = (lo < len(z) - 2) & (get(z, lo + 1) <= h)
            if not advance.any():
                break
            lo += advance
        z0 = get(z, lo)
        v0 = get(values, lo)
        slope = (get(values, lo + 1) - v0) / (get(z, lo + 1) - z0)
        bound = 0.02 if wind else 0.0
        slope = np.where(h < z0, np.clip(slope, -bound, bound), slope)
        out[k] = np.clip(v0 + (h - z0) * slope, lower, upper)
    return out


def remap_wind(dom, geom, op, hhl, hfl, h, backend):
    """Remap donor winds using the native HHL and three extra boundary levels."""
    from .solver import Wind

    u, v = [
        interpolate(
            geom,
            op.apply(np.load(f"{key}{h}.npy"), monotone=True, backend=backend),
            np.concatenate((hhl[:1], hfl)),
            True,
        )
        for key in ("U", "V")
    ]
    w = interpolate(geom, op.apply(np.load(f"W{h}.npy"), backend=backend), hhl, False)
    w = adjust_vertical_velocity(
        target_hhl_m=hhl,
        interpolated_w_ms=w,
        u_ms=u,
        v_ms=v,
        grid_sintheta=dom.rotation[0],
        grid_costheta=dom.rotation[1],
        x_m=dom.x,
        y_m=dom.y,
        target_hfl_m=hfl,
    )
    w = interpolate_interface_w_to_hfl(target_hhl_m=hhl, target_hfl_m=hfl, interface_w_ms=w)
    u, v = earth_to_grid_wind(u[:24], v[:24], *dom.rotation)
    return Wind(u, v, w[:24], 1.225 * np.exp(-dom.z / 8500.0))


def compare(weights, reference, backend="numpy"):
    from .analysis import Domain

    t0 = monotonic()
    dom = Domain(reference / "domain.nc")
    with nc.Dataset(reference / "domain.nc") as f:
        hhl = np.asarray(f["HHL"][:28], dtype=float)
        hfl = np.asarray(f["HFL"][:27], dtype=float)
    op = RBFWeights.read(weights)
    if grid_fingerprint(dom.lat, dom.lon) != op.target_fingerprint:
        raise ValueError("target grid")
    donors = np.load("donors.npy")
    ix = np.searchsorted(donors, op.donor_index)
    np.testing.assert_array_equal(donors[ix], op.donor_index)
    op = replace(op, donor_index=ix)
    geom, _ = _remap_vertical_interfaces(np.load("HHL.npy"), op, rbf_backend=backend)
    print("geometry", monotonic() - t0)
    states = []
    truth = []
    for h in [0, 1]:
        t0 = monotonic()
        states.append(remap_wind(dom, geom, op, hhl, hfl, h, backend))
        print("remap", h, monotonic() - t0)
        dt = DATE + timedelta(hours=h)
        t0 = monotonic()
        truth.append(dom.load(reference / dt.strftime("%Y%m%dT%H%M%S.nc"), dt))
        print("reference load", h, monotonic() - t0)
        for key in "uvw":
            err = abs(getattr(states[-1], key) - getattr(truth[-1], key))
            print("wind", h, key, err.mean(), err.max())
            if err.max() > 1e-3:
                raise ValueError("wind remap differs")
    with np.load(reference / "target.npz") as target:
        s = target["speed_m_s"][0]
        support = target["support"]
        assert target["domain_sha256"] == dom.digest and support.max() == 1 and support.min() >= 0
        np.testing.assert_array_equal(
            target["ending_utc"], np.array(["2020-01-14T01"], dtype="datetime64[s]")
        )

    def corrected(pair):
        t0 = monotonic()
        mean = sum(np.hypot(*dom.mesh.at10(w)) for w in pair) * 0.5
        out = dom.hour(*pair, mean + support * (s - mean), 0.75, increments=True)
        print("analysis", monotonic() - t0)
        return out

    a, b = [corrected(pair) for pair in (states, truth)]
    with nc.Dataset(reference / "result/20200114T00-01h.nc") as f:
        for k in ("speed", "u", "v"):
            np.testing.assert_allclose(f[k][0], b[k], atol=2.0e-5)
    delta = np.hypot(a["u"] - b["u"], a["v"] - b["v"])
    print("vector difference", delta.mean(), np.percentile(delta, [95, 99]), delta.max())
    for k in ("speed", "u", "v"):
        err = abs(a[k] - b[k])
        print(k, err.mean(), err.max())
    print("closure", a["max_flux_error"])


if __name__ == "__main__":
    if sys.argv[1] == "extract":
        extract(Path(sys.argv[2]))
    else:
        compare(Path(sys.argv[2]), Path(sys.argv[3]), os.environ.get("WIND_BACKEND", "numpy"))
