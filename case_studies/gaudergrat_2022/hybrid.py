"""Paired, local development case only. Run with python -m case_studies.gaudergrat_2022.hybrid."""

import argparse
from datetime import datetime, timedelta
from pathlib import Path
import csv
import os

import numpy as np
from pyproj import Transformer
from hybrid_wind.analysis import Domain
from hybrid_wind import column

BASE = datetime(2022, 5, 2)
EPOCH = datetime(2020, 1, 1)


def remap(x, y, lon, lat):
    e, n = Transformer.from_crs(4326, 2056, always_xy=True).transform(lon, lat)
    east, north = np.unique(x), np.unique(y)
    xx, yy = np.meshgrid(east, north)
    if not np.array_equal(xx.ravel(), x) or not np.array_equal(yy.ravel(), y):
        raise ValueError("not an ordered LV95 grid")

    def cell(a, b):
        if not np.all(np.diff(a) == 250):
            raise ValueError("wrong cell size")
        k = np.floor((b - a[0]) / 250 + 0.5).astype(int)
        if k.min() < 0 or k.max() >= a.size:
            raise ValueError("missing target coverage")
        return k

    return cell(north, n) * len(east) + cell(east, e)


def run(folder, archive, out, pilot, increments, tangent, compensate=False):
    if compensate and (not increments or tangent or pilot):
        raise ValueError("use --compensate with --increments only")
    domain = Domain(folder / "domain.nc")

    def load(h):
        dt = BASE + timedelta(hours=h)
        return domain.load(folder / dt.strftime("%Y%m%dT%H%M%S.nc"), dt)

    if pilot:
        states = [load(i) for i in range(3)]
        one = domain.hour(states[0], states[1])
        two = domain.hour(states[1], states[2])
        assert np.max(abs(one["speed"] - two["speed"])) > 0.01
        for result in [one, two]:
            print(result["speed"].mean(), result["speed"].max(), result["max_flux_error"])
        return
    with np.load(archive / "snapshots/mlwind-250-windows.npz") as ml:
        targets = ml["withheld"][:, remap(ml["x"], ml["y"], domain.lon, domain.lat)]
        t = ml["t"] - int((BASE - EPOCH).total_seconds() / 3600)
        np.testing.assert_array_equal(t, np.r_[13:22, 33:42])
    with np.load(archive / "context.npz") as ctx:
        e, n = Transformer.from_crs(4326, 2056, always_xy=True).transform(domain.lon, domain.lat)
        rea = ctx["NWP_WSPEED_10M_AV"]
        station_times = ctx["t"]
        columns = {}
        points = {}
        for name in ("ARO", "WFJ"):
            (k,) = np.flatnonzero(ctx["ids"] == name)
            columns[name] = k
            distances = np.hypot(e - ctx["x"][k], n - ctx["y"][k])
            if distances.min() > 180 or ctx["height_above_ground"][k] != 10:
                raise ValueError("station cell or height")
            points[name] = np.unravel_index(distances.argmin(), e.shape)
    with (archive / "H250-mast.csv").open() as f:
        stations = {(int(a["hour"]), a["station"]): a for a in csv.DictReader(f)}
    out.mkdir(parents=True, exist_ok=False)
    records = []
    last = None
    for h, mlspeed in zip(t.tolist(), targets):
        if last != h - 1:
            left = load(h - 1)
        right = load(h)
        if np.array_equal(left.u, right.u) and np.array_equal(left.v, right.v):
            raise ValueError("unchanged input")
        if compensate:
            if last != h - 1:
                base = column.prepare(domain.mesh, left)
            other = column.prepare(domain.mesh, right)
            hybrid = column.analyze(domain, base, other, mlspeed)
            base = other
            diag = dict(
                speed=hybrid.pop("diagnostic"),
                u=hybrid.pop("diagnostic_u"),
                v=hybrid.pop("diagnostic_v"),
            )
        else:
            diag = domain.hour(left, right, increments=increments)
            hybrid = domain.hour(left, right, mlspeed, 0.75, increments=increments, tangent=tangent)
        last, left = h, right
        for name, pt in points.items():
            r = stations[h, name]
            (i,) = np.flatnonzero(station_times == h + int((BASE - EPOCH).total_seconds() / 3600))
            raw = rea[i, columns[name]]
            records.append(
                dict(
                    site=name,
                    hour=h,
                    obs=float(r["obs"]),
                    ml=float(r["ml_withheld"]),
                    ml_cell=mlspeed[pt],
                    hicar=float(r["hicar"]),
                    rea=raw,
                    cheap=0.75 * float(r["ml_withheld"]) + 0.25 * raw,
                    diagnostic=diag["speed"][pt],
                    blend=0.75 * mlspeed[pt] + 0.25 * diag["speed"][pt],
                    hybrid=hybrid["speed"][pt],
                )
            )
        path = out / f"hour-{h}.npz"
        tmp = path.with_suffix(".partial.npz")
        values = dict(
            **hybrid,
            diagnostic=diag["speed"],
            diagnostic_u=diag["u"],
            diagnostic_v=diag["v"],
            increments=increments,
            tangent=tangent,
            compensate=compensate,
            ml=mlspeed,
            end_hour=h,
            static_sha256=domain.digest,
        )
        np.savez_compressed(tmp, **values)
        with np.load(tmp) as check:
            for k, v in values.items():
                np.testing.assert_array_equal(check[k], v)
        os.replace(tmp, path)
        path.with_suffix(".ready").touch()
    with (out / "stations.csv").open("w") as f:
        writer = csv.DictWriter(f, fieldnames=records[0])
        writer.writeheader()
        writer.writerows(records)
    for site in points:
        arr = [r for r in records if r["site"] == site]
        print(
            site,
            {
                k: round(float(np.mean([abs(row[k] - row["obs"]) for row in arr])), 4)
                for k in list(arr[0])[3:]
            },
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("forcing", type=Path)
    p.add_argument("archive", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--increments", action="store_true")
    p.add_argument("--compensate", action="store_true")
    p.add_argument("--tangent", action="store_true")
    p.add_argument("--pilot", action="store_true")
    args = p.parse_args()
    run(
        args.forcing,
        args.archive,
        args.out,
        args.pilot,
        args.increments,
        args.tangent,
        args.compensate,
    )
