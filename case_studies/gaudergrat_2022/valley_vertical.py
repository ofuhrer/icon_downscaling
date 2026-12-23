"""Reconstruct the lower extrapolation at the valley point and two station cells."""

from pathlib import Path
import csv
import sys
import netCDF4 as nc
import numpy as np

SITES = {"point": (110, 80), "MMSAS": (111, 84), "DAV": (56, 99)}


def extract():
    a = {}
    rows = np.array([j * 161 + i for j, i in SITES.values()])
    with nc.Dataset("32km_200m/static/rea_l_weights.nc") as f:
        a["idx"] = idx = f["donor_index"][rows].data
        a["weights"] = f["weight"][rows].data
    with nc.Dataset("32km_200m/domain.nc") as f:
        for k in ["HHL", "HFL"]:
            a[k] = f[k][:].data.reshape(-1, 161 * 161)[:, rows]
    for h in [14, 15]:
        with nc.Dataset(f"native-6011190/column-{h}.nc") as f:
            for k in ["HHL", "U", "V"]:
                if h == 15 and k == "HHL":
                    continue
                a[k + str(h)] = np.stack([f[k][j].data[idx] for j in range(len(f[k]))])
    tmp = Path("donor.part.npz")
    np.savez(tmp, **a)
    with np.load(tmp) as b:
        for k in a:
            np.testing.assert_array_equal(a[k], b[k])
    tmp.rename("donor.npz")
    Path("donor.ready").touch()


def replay(donor, dest):
    from preprocessing.hicarprep.pipeline import _remap_vertical_interfaces
    from preprocessing.hicarprep.remap import RBFWeights
    from preprocessing.hicarprep.vertical import (
        build_column_remap_plan,
        _interpolate_with_column_plan,
    )

    d = np.load(donor)
    prep = np.load("native.npz")["prepared"]
    mat = RBFWeights(np.arange(30).reshape(3, 10), d["weights"], (3,), "source", "target")
    z, _ = _remap_vertical_interfaces(d["HHL14"].reshape(81, 30).astype(float), mat)
    rows = []
    for i, (site, (j, col)) in enumerate(SITES.items()):
        plan = build_column_remap_plan(
            source_hhl_m=z[:, i], target_hhl_m=d["HHL"][:, i], target_hfl_m=d["HFL"][:, i]
        )
        assert plan.usable_start == 0 and plan.below_usable_source[0]
        for h in [14, 15]:
            for component, k in enumerate(("U", "V")):
                a = mat.apply(d[k + str(h)].reshape(80, 30).astype(float), monotone=True)[:, i]
                val = _interpolate_with_column_plan(plan, a, lower_gradient_bounds=(-0.02, 0.02))[0]
                actual = prep[h, component, j, col]
                np.testing.assert_allclose(val, actual, atol=1e-4)
                shear = (a[1] - a[0]) / np.diff(plan.source_z_m)[0]
                rows.append(
                    dict(
                        site=site,
                        hour_utc=h,
                        component=k,
                        source_ground=z[0, i],
                        target_ground=d["HHL"][0, i],
                        from_asl=plan.source_z_m[0],
                        to_asl=plan.target_z_m[0],
                        from_ms=a[0],
                        level2_ms=a[1],
                        shear_s=shear,
                        limited_shear_s=np.clip(shear, -0.02, 0.02),
                        replay_ms=val,
                        prepared_ms=actual,
                    )
                )
    with open(dest, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        extract()
    else:
        replay(*sys.argv[1:])
