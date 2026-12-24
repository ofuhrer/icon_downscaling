"""Prepare 2–3 May 2022 one-way nests from the verified 780 control."""
import argparse
from datetime import datetime
from pathlib import Path
import re
import tempfile

from netCDF4 import Dataset
import numpy as np

from forcing import CH1, ROOT, TUNED, require, times
from prepare import GRID_NAME, link

CASE = ROOT / "nest500"
CONTROL = ROOT / "replay02"
CHILD = "gaudergrat_R19B09.nc"
INNER = "gaudergrat_R19B10.nc"
FINE = "gaudergrat_R19B11.nc"
D03_UUID = "b9651ca7-0377-8d3c-bab1-681467632a20"
D02_UUID = "6eaac033-2438-1b00-a411-d5aa648f2bc0"


def validate(grid, ext, sea, parent=None, day=2):
    with Dataset(grid) as d, Dataset(parent if parent else CONTROL / GRID_NAME) as a:
        spec = {CH1: (9, 25085), D02_UUID: (10, 36034), D03_UUID: (11, 63854)}
        uuid = a.uuidOfHGrid.lower()
        require(d.uuidOfParHGrid.lower() == uuid and uuid in spec, "parent UUID")
        level, expected = spec[uuid]
        if level == 11:
            expected = {"bdae3633-0747-1fa5-d3b2-1cba3b782b80": 63854,
                        "8f6d2320-af1b-7737-d605-de96593e2de0": 50242}[d.uuidOfHGrid.lower()]
        scale = 2 ** (level - 9)
        require(d.grid_root == 19 and d.grid_level == level, "child resolution")
        p = d["parent_cell_index"][:].data - 1
        require(p.min() >= 0 and p.max() < len(a.dimensions["cell"]), "parent indices")
        cells, counts = np.unique(p, return_counts=True)
        require(len(cells) == expected and (counts == 4).all(), "refinement")
        area = d["cell_area"][:]
        require(250000 / scale**2 < area.min() < area.max() < 270000 / scale**2, "area")
        distance = 6371000 * np.hypot((d["clon"][:] - a["clon"][:][p]) * np.cos(d["clat"][:]),
                                      d["clat"][:] - a["clat"][:][p])
        require(distance.max() < 500 / scale, "child outside parent")
        print("child", d.uuidOfHGrid, len(p), "spacing", np.sqrt(area.mean()))
        with Dataset(ext) as f:
            require(d.uuidOfHGrid.lower() == f.uuidOfHGrid.lower(), "EXTPAR UUID")
            for key in ("clat", "clon"):
                np.testing.assert_allclose(f[key][:], d[key][:], rtol=0, atol=4e-8)
            for key in ("FR_LAND", "FR_LAKE", "topography_c", "HORIZON", "Z0", "SOILTYP"):
                v = f[key][:]
                require(not np.ma.count_masked(v) and np.isfinite(v).all(), key)
                print(key, v.shape, v.min(), v.max())
            require(f["HORIZON"].shape == (24, len(p)), "horizon")
            require((1 - f["FR_LAND"][:] - f["FR_LAKE"][:]).max() < 1e-5, "unexpected sea")
        for field in ("SST", "SIC"):
            with Dataset(sea / (field.lower() + ".nc")) as f:
                times(f, [datetime(2022, 5, day), datetime(2022, 5, day + 1)])
                for key in ("clat", "clon"):
                    np.testing.assert_allclose(f[key][:], np.rad2deg(d[key][:]), rtol=0, atol=2e-5)
                v = f[field][:]
                require(v.shape == (2, len(p)) and np.ma.count_masked(v) == v.size, field)


def namelist(dest, fixed_sst=False, standalone=False, layout="multi", d03=None, afternoon=False,
             d04=None, day=2, fine_dh=None, substeps=None, dt=10, relax=None):
    control = ROOT / f"replay{day:02}"
    data = (control / "icon.namelist").read_text().replace(str(control), str(dest))
    grids = [GRID_NAME, CHILD] + ([INNER] if d03 else []) + ([FINE] if d04 else [])
    ndom = len(grids)

    def change(key, value=None):
        nonlocal data
        pattern = rf"(?im)^(\s*{key}\s*=[ \t]*)([^!\n]+)"
        def replace(m):
            old = m[2].strip()
            return m[1] + (value if value else ", ".join([old] * ndom)) + " "
        data, n = re.subn(pattern, replace, data)
        require(n == 1, (key, n))

    # The REA-L build rejects adaptive nblocks_c for multiple domains.
    change("nblocks_c", "0")
    # Pad all domains to one block per rank for the shared mode-6 SST buffers.
    nproma = {"multi": 12288, "pad24": 50688, "pad12": 98304}[layout]
    change("nproma_sub", f"12288\n nproma = {nproma}")
    if fixed_sst:
        change("sstice_mode", "1")
    if standalone:
        return data
    for key in ("num_lev n_iter_smooth_topo hgtdiff_max_smooth_topo heightdiff_threshold "
                "lredgrid_phys lfeedback damp_height rayleigh_coeff inwp_gscp inwp_convection "
                "lshallowconv_only lgrayzone_deepconv inwp_radiation inwp_cldcover inwp_turb "
                "inwp_satad inwp_sso inwp_gwd inwp_surface latm_above_top ldetrain_conv_prec "
                "dt_rad islope_rad").split():
        change(key)
    if dt != 10:
        change("dtime", f"{dt}.")
    if relax is not None:
        change("nudge_max_coeff", str(relax))
    if substeps is not None:
        change("ndyn_substeps", str(substeps))
    if fine_dh is not None:
        require(d04 and fine_dh > 0, "D04 only")
        change("heightdiff_threshold", f"1500., 1500., 1500., {fine_dh}.")
    change("dynamics_grid_filename", ", ".join(f"'{g}'" for g in grids))
    change("dynamics_parent_grid_id", ", ".join(str(j) for j in range(ndom)))
    change("start_time", ", ".join(f"{j*1800}." for j in range(ndom)))
    change("extpar_filename", "'extpar_<gridfile>'")
    change("sst_td_filename", "'sst_<gridfile>'")
    change("ci_td_filename", "'sic_<gridfile>'")
    radar = [f"'radardata_2022050{day}00.grib'"] + [f"'NO_D{j:02}_RADAR'" for j in range(2, ndom+1)]
    change("radardata_file", ", ".join(radar))
    change("dt_sso", ", ".join(["120."] * len(grids)))

    # initialize_nest writes these child arrays based on D01 output flags.
    def output(dom, label, start):
        # Match the HICAR archives at five-minute intervals for both clock tests.
        window = "43200.,75600.,300." if day == 2 else "28800.,61200.,300."
        bounds = window if afternoon else f"{start}.,7200.,600."
        return f"""
&output_nml
 dom = {dom}
 filetype = 4
 output_filename = '{label}'
 filename_format = '{dest}/out/<output_filename>_<ddhhmmss>'
 output_grid = .false.
 output_time_unit = 1
 output_bounds = {bounds}
 steps_per_file = 1
 mode = 1
 ml_varlist = 'U_10M','V_10M','PS','T_2M','T_G','H_SNOW','W_SNOW','HSURF','HHL',
              'U','V','W','T','QV','TKE','TOT_PREC','ttend_lhn','qvtend_lhn',
              'LPI','LPI_MAX','DBZ_CMAX'
/
"""

    return data + "".join(output(j, label, 1800 * (j - 1) + 600)
                          for j, label in enumerate(["child", "inner", "fine"][:ndom-1], 2))


def stage(dest, grid, ext, sea, fixed_sst=False, standalone=False, layout="multi", d03=None,
          afternoon=False, d04=None, day=2, sea03=None, fine_dh=None, substeps=None, dt=10, relax=None,
          split=None):
    root = ROOT / "nest127" if d04 else ROOT / "nest255" if d03 else CASE
    control = ROOT / f"replay{day:02}"
    cycle = f"202205{day:02}00"
    end = (21 if day == 2 else 17) if afternoon else 2
    require(dest.parent == root and not dest.exists(), dest)
    require((control / "FINISHED").is_dir(), "control missing")
    if day == 3:
        require(sea03 and (sea03 / "READY").is_file(), "3 May sea files missing")
    if afternoon or d04:
        require(d03 and layout == "pad24", "requires the qualified 24-worker D03 setup")
        require((ROOT / "nest255/pad24/FINISHED").is_dir(), "D03 pilot missing")
    for hour in range(end + 1):
        require((ROOT / cycle / f"lbff00{hour:02}0000.nc").is_file(), hour)
    children = [(CHILD, grid, ext, sea)]
    for label, bundle, level in [(INNER, d03, 10), (FINE, d04, 11)]:
        if bundle:
            require(not standalone and not fixed_sst and layout in ("pad12", "pad24"),
                    "nested mode 6 requires one cell block per domain")
            require((bundle / "READY").is_file(), "child bundle missing")
            children.append((label, bundle / f"gaudergrat_R19B{level}_DOM01.nc",
                             bundle / "external_parameter.nc", bundle))
    work = Path(tempfile.mkdtemp(prefix=".nest-", dir=root))
    parent = control / GRID_NAME
    for j, (label, child, param, ocean) in enumerate(children, 2):
        if day == 3:
            ocean = sea03 / f"d{j:02}"
        validate(child, param, ocean, parent, day)
        link(child, work / label)
        link(param, work / ("extpar_" + label))
        for var in ("sst", "sic"):
            link(ocean / (var + ".nc"), work / (var + "_" + label))
        parent = child
    for name in ("ready", "out", "obs"):
        (work / name).mkdir()
    for file in control.iterdir():
        if file.is_symlink():
            link(file, work / file.name)
    for name in ("lff" + cycle, "snow_ana_inc", "sst.nc", "sic.nc"):
        link(control / "out" / name, work / "out" / name)
    radar = f"radardata_{cycle}.grib"
    link(control / "obs" / radar, work / "obs" / radar)
    link(control / TUNED, work / ("extpar_" + GRID_NAME))
    for var in ("sst", "sic"):
        link(control / "out" / (var + ".nc"), work / (var + "_" + GRID_NAME))
    master = (control / "icon_master.namelist").read_text()
    if split is not None:
        require(d04 and 90 < split < end*60 and 2*split > end*60, "single checkpoint")
        require(master.count("&time_nml") == 1, "time namelist")
        master = master.replace("&time_nml", f"&time_nml\n dt_restart = {split*60}.")
        (work / "split").write_text(f"{split}\n")
    midnight = f"2022-05-{day+1:02}T00:00:00Z"
    require(master.count(midnight) == 1, "master end time")
    (work / "icon_master.namelist").write_text(
        master.replace(midnight, f"2022-05-{day:02}T{end:02}:00:00Z"))
    (work / "icon.env").write_bytes((control / "icon.env").read_bytes())
    (work / "icon.namelist").write_text(namelist(dest, fixed_sst, standalone, layout, d03,
                                                  afternoon, d04, day, fine_dh, substeps, dt, relax))
    (work / "cycle").write_text(f"{cycle} {60 * end}\n")
    (work / "workers").write_text("24\n" if layout == "pad24" else "12\n")
    work.rename(dest)
    (dest / "PREPARED").touch(exist_ok=False)
    print(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("dest", "grid", "ext", "sea"):
        parser.add_argument(name, type=lambda x: Path(x).resolve())
    parser.add_argument("--afternoon", action="store_true", help="run through the selected lidar window")
    parser.add_argument("--day", type=int, choices=(2, 3), default=2)
    parser.add_argument("--split", type=int, help="stop for restart at this minute")
    parser.add_argument("--dt", type=int, choices=[6, 10], default=10, help="D01 physics step")
    parser.add_argument("--relax", type=float, choices=[0.02, 0.075], help="lateral nudging coefficient")
    parser.add_argument("--substeps", type=int, choices=[5, 7], help="dynamical substeps on all grids")
    parser.add_argument("--fine-dh", type=int, help="local terrain smoothing threshold in m on D04")
    parser.add_argument("--d04", type=lambda x: Path(x).resolve(), help="127 m bundle")
    parser.add_argument("--sea03", type=lambda x: Path(x).resolve(), help="3 May child sea files")
    parser.add_argument("--d03", type=lambda x: Path(x).resolve(), help="validated 255 m bundle")
    parser.add_argument("--fixed-sst", action="store_true", help="hold initial SST constant (mode 1)")
    parser.add_argument("--standalone", action="store_true", help="same blocking, D01 only")
    layouts = parser.add_mutually_exclusive_group()
    layouts.add_argument("--single-block", dest="layout", action="store_const", const="pad24",
                         help="pad both domains for 24 workers")
    layouts.add_argument("--original-layout", dest="layout", action="store_const", const="pad12",
                         help="pad both domains for the original 12 workers")
    args = parser.parse_args()
    if args.d03 and (args.fixed_sst or args.standalone or not args.layout):
        parser.error("--d03 requires a single-block layout and nested mode 6")
    if args.layout is None:
        if not args.fixed_sst and not args.standalone:
            parser.error("choose --single-block or --original-layout for nested SST mode 6")
        args.layout = "multi"
    stage(**vars(args))
