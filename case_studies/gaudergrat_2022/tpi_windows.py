"""Verify the paired TPI test on the matched domain before publishing either series."""
import json
import os
from pathlib import Path
import re
import sys

import netCDF4 as nc
import numpy as np

from valley_reduce import targets


def reduce(path, dx, duration, mode):
    m = json.loads((path / "segment.json").read_text())
    assert m["status"] == "complete" and not m["validation_warnings"] and m["wind_iterations"] in ((6, 10) if dx == 100 else (6,))
    assert m["hicar_commit"] == "e0ad61941d6e4a02ea9cd2bf6d62d5beb37d435d"
    assert m["output_times"] == 1+duration*12 and m["forcing_records"] == duration+1
    assert Path(m["restart"]).stat().st_size and m["restart_time"] == m["end"]
    assert (path / "column_mode.txt").read_text().strip() == "tpi-"+mode
    assert "adjoint_projection [PASSED]" in (path / "column_test.log").read_text()
    config = (path / "input.nml").read_text().replace(str(path), "<RUN>")
    assert "thermal = .False." in config and "Sx = .True." in config
    residual = np.array(re.findall(r"adjoint conservation: relative_Bq=\s*(\S+)",
                                   (path/"model.out").read_text()), float)
    assert len(residual) == duration+1 and residual.max() <= 2e-5
    with nc.Dataset(m["static"]) as f:
        x = np.asarray(f["x"][:])
        np.testing.assert_array_equal(x, np.arange(-16000, 16001, dx))
        np.testing.assert_array_equal(f["y"][:], x)
        topo = f["topo"][:].filled(np.nan)
    trace = targets(path, duration+1, len(x))
    np.testing.assert_array_equal(trace[:, 1], trace[:, 2])
    stamps, wind = [], []
    for name in sorted((path/"output").glob("*.nc")):
        with nc.Dataset(name) as f:
            t = f["time"]
            stamps.extend(nc.date2num(nc.num2date(t[:], t.units), "seconds since 2022-05-02"))
            wind.append(np.stack([f[k][:].filled(np.nan) for k in ("u10m","v10m")], axis=1))
    np.testing.assert_array_equal(np.rint(stamps), np.arange(duration*12+1)*300)
    wind = np.concatenate(wind)
    assert np.isfinite(wind).all()
    sp = np.hypot(wind[:,0], wind[:,1])
    assert sp.shape == (len(stamps),len(x),len(x))
    print(mode, sp.shape, "max residual and speed", residual.max(), sp.max())
    hours = np.r_[13:22,33:42] if duration == 41 else np.arange(1,duration+1)
    def hourly(a):
        return np.stack([(.5*(a[t]+a[t-12])+a[t-11:t].sum(0))/12 for t in hours*12])
    record = dict(axis=x, hours=hours, topo=topo, speed=hourly(sp), vector=hourly(wind),
                  job=int(path.name.split("-")[-1]), revision=m["hicar_commit"], mode=mode)
    return m, config, trace, record


def pair(root, dx, duration, on, off, out):
    runs = root / f"32km_{dx}m"
    a, first, u, ctrl = reduce(runs/f"run-{on}", dx, duration, "on")
    b, second, v, test = reduce(runs/f"run-{off}", dx, duration, "off")
    for k in ["static","executable","start","end","hicar_commit","output_times","forcing_records","wind_iterations"]:
        assert a[k] == b[k], k
    assert first == second
    np.testing.assert_array_equal(u[:,0], v[:,0])
    change = np.abs(u[:,1]-v[:,1])
    delta = abs(ctrl["speed"]-test["speed"])
    print(dx, "max target response", np.nanmax(change), "max hourly response", delta.max())
    assert np.nanmax(change) > .01 and delta.max() > .01
    tmp = out.with_name(out.name+".partial")
    tmp.mkdir()
    for name, obj in [("on",ctrl),("off",test)]:
        folder = tmp/name
        folder.mkdir()
        path = folder/f"speed-{dx}.npz"
        np.savez_compressed(path, **obj)
        with np.load(path) as f:
            for k in obj:
                np.testing.assert_array_equal(f[k], obj[k])
    os.replace(tmp,out)
    (out/"READY").touch()


if __name__ == "__main__":
    pair(Path(sys.argv[1]), *map(int, sys.argv[2:6]), Path(sys.argv[6]))
