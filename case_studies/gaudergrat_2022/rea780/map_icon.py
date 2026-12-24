"""Reduce full ICON triangles to scalar hourly means over the 32 km map."""
from pathlib import Path
from datetime import datetime, timedelta
import sys
import os

import numpy as np

GRIDS = ["icon_grid_0001_R19B08_mch.nc"] + [f"gaudergrat_R19B{i:02}.nc" for i in (9, 10, 11)]
LABELS = ["lffm", "child_", "inner_", "fine_"]


def publish(file, **data):
    assert not file.exists()
    tmp = file.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **data)
    with np.load(tmp) as f:
        for k, a in data.items():
            np.testing.assert_array_equal(f[k], a)
    os.replace(tmp, file)
    file.with_suffix(".ready").touch()


def grid(path):
    from netCDF4 import Dataset
    with Dataset(path) as g:
        lon, lat = (np.degrees(g[k][:].data) for k in ("clon", "clat"))
        r = 111.2*np.hypot((lon-9.797038053)*np.cos(np.radians(lat)), lat-46.856781515)
        cells = np.flatnonzero(r <= 25)
        vi, ix = np.unique(g["vertex_of_cell"][:].data.T[cells]-1, return_inverse=True)
        assert vi.min() >= 0
        return dict(cells=cells, tri=ix.reshape(-1, 3), uuid=g.uuidOfHGrid.lower(),
                    vlon=np.degrees(g["vlon"][:].data[vi]), vlat=np.degrees(g["vlat"][:].data[vi]))


def reduce(run, dom, dest):
    assert (run / "FINISHED").is_dir()
    cycle, duration = (run / "cycle").read_text().split()
    start = datetime.strptime(cycle, "%Y%m%d%H")
    end = int(duration)
    assert (start.day, end) in [(2, 1260), (3, 1020)]
    if dom == 1:
        from verify import fields
        d = dict(np.load(dest / "parent.npz"))
    else:
        from netCDF4 import Dataset, num2date
        d = grid(run / GRIDS[dom-1])
    step = 10 if dom == 1 else 5
    speed = []
    for minute in range(end-540, end+1, step):
        valid = start + timedelta(minutes=minute)
        file = run / "out" / (LABELS[dom-1] + valid.strftime("00%H%M00"))
        if dom == 1:
            a = fields(file, valid.strftime("%Y%m%d%H%M"))
            u, v = a["U_10M"], a["V_10M"]
        else:
            with Dataset(file.with_suffix(".nc")) as f:
                t = f["time"]
                assert t.size == 1 and num2date(t[0], t.units) == valid
                assert f.uuidOfHGrid.lower() == d["uuid"]
                u, v = (f[k][:].squeeze() for k in ("u_10m", "v_10m"))
                assert not np.ma.count_masked(u) and not np.ma.count_masked(v)
        speed.append(np.hypot(u[d["cells"]], v[d["cells"]]))
    a = np.asarray(speed)
    n = 60//step
    assert len(a) == 9*n+1 and np.isfinite(a).all() and a.max() < 90
    means = np.stack([(.5*(a[t-n]+a[t])+a[t-n+1:t].sum(axis=0))/n for t in range(n, len(a), n)])
    hours = np.arange(end//60-8, end//60+1) + 24*(start.day-2)
    print(run, dom, means.shape, means.min(), means.max(), flush=True)
    publish(dest / f"map{dom}.npz", **d, hours=hours, speed=means)


if __name__ == "__main__":
    run, dest = map(Path, sys.argv[1:3])
    if sys.argv[3] == "children":
        dest.mkdir()
        publish(dest / "parent.npz", **grid(run / GRIDS[0]))
        for i, name in enumerate(GRIDS[1:], 2):
            if (run / name).is_file():
                reduce(run, i, dest)
    else:
        reduce(run, 1, dest)
