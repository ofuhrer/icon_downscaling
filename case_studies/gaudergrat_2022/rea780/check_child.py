"""Check one-way D02/D03/D04 initialization, dynamics and radar isolation on 2–3 May."""
import argparse
from datetime import datetime, timedelta
from pathlib import Path
import re

import numpy as np
from netCDF4 import Dataset, num2date

from nest500 import CHILD, INNER, FINE, require

FIELDS = ("u_10m v_10m PS T_2M T_G H_SNOW W_SNOW HSURF HHL U V W T QV TKE "
          "tot_prec ttend_lhn qvtend_lhn lpi lpi_max dbz_cmax").split()


def verify(run, reference=None, inner=False, fine=False, extract=None):
    dom = 4 if fine else 3 if inner else 2
    first, gridfile, label = {2: (40, CHILD, "child"), 3: (70, INNER, "inner"),
                              4: (100, FINE, "fine")}[dom]
    dt = float(re.search(r"(?im)^\s*dtime\s*=\s*([\d.]+)", (run / "icon.namelist").read_text())[1])
    require(dt in (6, 10), dt)
    dt = int(dt)
    per_ten = int(600 / dt) * 2 ** (dom-1)
    cycle, duration = (run / "cycle").read_text().split()
    midnight = datetime.strptime(cycle, "%Y%m%d%H")
    end = int(duration)
    start, interval = (first, 10) if end == 120 else (end-540, 5)
    require((run / "FINISHED").is_dir(), "incomplete integration")
    if reference is not None:
        require((reference / "FINISHED").is_dir(), "incomplete reference")
    log = (run / "icon.log").read_text(encoding="latin1")
    require(f"NO_D0{dom}_RADAR not found, llhn/llhnverif set to false" in log, "child LHN")
    require(f"Nest initialization, domain  {dom-1} => {dom}" in log and "Switching back to GPU" in log,
            "online initialization")
    lhn = (run / "lhn.log").read_text(encoding="latin1")
    down = [int(n) for n in re.findall(r"points with downscaling *: *(\d+)", lhn)]
    require(len(down) == end * 60 // dt and max(down) > 0 and "LHN turned off due" not in log
            and "radar_data_td_dom_01" in log
            and f"radar_data_td_dom_0{dom}" not in log, "D01 radar activity")
    pattern = rf"average \|dPS/dt\| = +([\d.]+) Pa/s in domain  {dom}"
    pressure = np.array([float(s) for s in re.findall(pattern, log)])
    expected = (end-first+10) * per_ten // 10
    if (run / "split").exists():
        # compute_dpsdt skips the first difference when pres_sfc_old is zero.
        # Verify its precise location and the count on every other step.
        restart_step = int((run / "split").read_text()) * 60 // dt + 1
        steps = list(re.finditer(r"Time step: +(\d+), model time:", log))
        require([int(m[1]) for m in steps] == list(range(1, end*60//dt+1)), "step sequence")
        for i, step in enumerate(steps, 1):
            stop = steps[i].start() if i < len(steps) else len(log)
            count = len(re.findall(pattern, log[step.end():stop]))
            nominal = 2 ** (dom-1) if i > (first-10) * 60 // dt else 0
            require(count == nominal - int(i == restart_step), ("pressure count", i, count))
        expected -= 1
    require(pressure.size == expected and np.isfinite(pressure).all(), "pressure diagnostics")
    print("D01 LHN downscaling counts", len(down), max(down))
    print(f"D0{dom} mean |dPS/dt| Pa/s", len(pressure), "peak", pressure.max(),
          "after 10 min", pressure[per_ten-1], "last", pressure[-1])
    with Dataset(run / gridfile) as grid:
        uuid = grid.uuidOfHGrid
        lon, lat = np.degrees(grid["clon"][:]), np.degrees(grid["clat"][:])
        dist = 111.2 * np.hypot((lon - 9.797038053) * np.cos(np.radians(lat)), lat - 46.856781515)
        near = dist <= 5
        require(near.any(), "centre outside grid")
        if extract:
            cells = np.where(dist <= 17)[0]
            core = np.where(dist[cells] <= 2.5)[0]
            vertices, tri = np.unique(grid["vertex_of_cell"][:].data.T[cells] - 1, return_inverse=True)
            require(vertices.min() >= 0, "grid connectivity")
            sample = dict(lon=lon.data[cells], lat=lat.data[cells], core=core, cells=cells,
                          tri=tri.reshape(-1, 3), uuid=uuid, cycle=cycle,
                          vlon=np.degrees(grid["vlon"][:].data[vertices]),
                          vlat=np.degrees(grid["vlat"][:].data[vertices]))
            series = {key: [] for key in ("time", "u10", "v10", "U", "V", "W")}
    print("minute max_speed10 max_abs_w min_qv snow_cells_5km max_snow_5km max_speed10_5km")
    for minute in range(start, end + 1, interval):
        name = f"{label}_00{minute // 60:02}{minute % 60:02}00.nc"
        with Dataset(run / "out" / name) as d:
            require(d.uuidOfHGrid.lower() == uuid.lower(), name)
            time = d["time"]
            require(time.size == 1 and num2date(time[0], time.units) ==
                    midnight + timedelta(minutes=minute), name)
            data = {}
            for var in FIELDS:
                a = d[var][:].squeeze()
                require(a.shape[-1] == lon.size and not np.ma.count_masked(a)
                        and np.isfinite(a).all(), (name, var))
                if var in ("ttend_lhn", "qvtend_lhn"):
                    require(not np.any(a), (name, var))
                if var in ("H_SNOW", "W_SNOW", "PS", "TKE", "QV"):
                    require(a.min() >= 0, (name, var, a.min()))
                if var in ("U", "V", "u_10m", "v_10m", "W", "QV", "H_SNOW", "HHL", "HSURF"):
                    data[var] = a.data
            h = data["HHL"]
            require(h.shape[0] == 81 and np.all(h[:-1] > h[1:]), "layer thickness")
            np.testing.assert_allclose(h[-1], data["HSURF"], atol=1e-4, rtol=0)
            if minute == start:
                print("min dz, nearest distance km, height m", (h[:-1]-h[1:]).min(),
                      dist.min(), h[-1, dist.argmin()])
            if extract:
                if "HHL" not in sample:
                    sample["HHL"] = h[:-26:-1, cells[core]]
                    sample["surface"] = h[-1, cells]
                np.testing.assert_array_equal(sample["HHL"], h[:-26:-1, cells[core]])
                np.testing.assert_array_equal(sample["surface"], h[-1, cells])
                series["time"].append(int((midnight - datetime(2022, 5, 2)).total_seconds()) + minute * 60)
                for k in ("u", "v"):
                    series[k+"10"].append(data[k+"_10m"][cells])
                for k in ("U", "V", "W"):
                    levels = 25 if k == "W" else 24
                    series[k].append(data[k][:-levels-1:-1, cells[core]].copy())
            speed = np.hypot(data["u_10m"], data["v_10m"])
            snow = data["H_SNOW"][near]
            print(minute, speed.max(), np.abs(data["W"]).max(), data["QV"].min(),
                  np.count_nonzero(snow), snow.max(), speed[near].max(), flush=True)
            if reference is not None:
                with Dataset(reference / "out" / name) as ref:
                    require(ref.uuidOfHGrid.lower() == uuid.lower()
                            and num2date(ref["time"][0], ref["time"].units) ==
                            num2date(time[0], time.units), "reference grid or time")
                    diff = np.hypot(data["u_10m"] - ref["u_10m"][0, 0],
                                    data["v_10m"] - ref["v_10m"][0, 0])
                    require(not np.ma.count_masked(diff) and np.isfinite(diff).all(), "reference wind")
                    print("10 m vector difference", minute, "mean", diff.mean(), "max", diff.max(),
                          "max within 5 km", diff[near].max(), flush=True)

    if extract:
        require(extract.suffix == ".npz" and not extract.exists(), extract)
        tmp = extract.with_suffix(".tmp.npz")
        np.savez_compressed(tmp, **sample, **series)
        with np.load(tmp) as check:
            for key, value in {**sample, **series}.items():
                np.testing.assert_array_equal(value, check[key])
        tmp.rename(extract)
        extract.with_suffix(".ready").touch()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("reference", type=Path, nargs="?")
    parser.add_argument("--extract", type=Path, help="publish ridge winds and 17 km surface disk")
    domains = parser.add_mutually_exclusive_group()
    domains.add_argument("--fine", action="store_true", help="verify D04")
    domains.add_argument("--inner", action="store_true", help="verify D03 instead of D02")
    verify(**vars(parser.parse_args()))
