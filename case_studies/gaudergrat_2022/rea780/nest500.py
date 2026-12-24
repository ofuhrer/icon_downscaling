"""Prepare 2 May 2022 one-way nests from the verified 780 control."""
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
D02_UUID = "6eaac033-2438-1b00-a411-d5aa648f2bc0"


def validate(grid, ext, sea, parent=None):
    inner = parent is not None
    scale = 2 if inner else 1
    with Dataset(grid) as d, Dataset(parent if inner else CONTROL / GRID_NAME) as a:
        require(d.uuidOfParHGrid.lower() == a.uuidOfHGrid.lower() == (D02_UUID if inner else CH1),
                "parent UUID")
        require(d.grid_root == 19 and d.grid_level == (10 if inner else 9), "child resolution")
        p = d["parent_cell_index"][:].data - 1
        require(p.min() >= 0 and p.max() < len(a.dimensions["cell"]), "parent indices")
        cells, counts = np.unique(p, return_counts=True)
        require(len(cells) == (36034 if inner else 25085) and (counts == 4).all(), "refinement")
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
                times(f, [datetime(2022, 5, 2), datetime(2022, 5, 3)])
                for key in ("clat", "clon"):
                    np.testing.assert_allclose(f[key][:], np.rad2deg(d[key][:]), rtol=0, atol=2e-5)
                v = f[field][:]
                require(v.shape == (2, len(p)) and np.ma.count_masked(v) == v.size, field)


def namelist(dest, fixed_sst=False, standalone=False, layout="multi", d03=None, afternoon=False):
    data = (CONTROL / "icon.namelist").read_text().replace(str(CONTROL), str(dest))

    def change(key, value=None):
        nonlocal data
        pattern = rf"(?im)^(\s*{key}\s*=[ \t]*)([^!\n]+)"
        def replace(m):
            old = m[2].strip()
            return m[1] + (value if value else ", ".join([old] * (3 if d03 else 2))) + " "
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
    grids = [GRID_NAME, CHILD] + ([INNER] if d03 else [])
    change("dynamics_grid_filename", ", ".join(f"'{g}'" for g in grids))
    change("dynamics_parent_grid_id", "0, 1, 2" if d03 else "0, 1")
    change("start_time", "0., 1800., 3600." if d03 else "0., 1800.")
    change("extpar_filename", "'extpar_<gridfile>'")
    change("sst_td_filename", "'sst_<gridfile>'")
    change("ci_td_filename", "'sic_<gridfile>'")
    change("radardata_file", "'radardata_2022050200.grib', 'NO_D02_RADAR'" +
           (", 'NO_D03_RADAR'" if d03 else ""))
    change("dt_sso", ", ".join(["120."] * len(grids)))

    # initialize_nest writes these child arrays based on D01 output flags.
    def output(dom, label, start):
        # Match the HICAR archives at five-minute intervals for both clock tests.
        bounds = '43200.,75600.,300.' if afternoon else f'{start}.,7200.,600.'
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

    return data + output(2, "child", 2400) + (output(3, "inner", 4200) if d03 else "")


def stage(dest, grid, ext, sea, fixed_sst=False, standalone=False, layout="multi", d03=None, afternoon=False):
    root = ROOT / "nest255" if d03 else CASE
    require(dest.parent == root and not dest.exists(), dest)
    if afternoon:
        require(d03 and layout == "pad24", "afternoon requires the qualified 24-worker D03 setup")
        require((root / "pad24" / "FINISHED").is_dir(), "D03 pilot missing")
        for hour in range(22):
            require((ROOT / "2022050200" / f"lbff00{hour:02}0000.nc").is_file(), hour)
    if d03:
        require(not standalone and not fixed_sst and layout in ("pad12", "pad24"),
                "D03 requires one cell block per domain")
        require((d03 / "READY").is_file(), "D03 bundle missing")
        inner = d03 / "gaudergrat_R19B10_DOM01.nc"
        validate(inner, d03 / "external_parameter.nc", d03, parent=grid)
    require((CONTROL / "FINISHED").is_dir(), "control missing")
    validate(grid, ext, sea)
    work = Path(tempfile.mkdtemp(prefix=".nest-", dir=root))
    for name in ("ready", "out", "obs"):
        (work / name).mkdir()
    for file in CONTROL.iterdir():
        if file.is_symlink():
            link(file, work / file.name)
    for name in ("lff2022050200", "snow_ana_inc", "sst.nc", "sic.nc"):
        link(CONTROL / "out" / name, work / "out" / name)
    radar = "radardata_2022050200.grib"
    link(CONTROL / "obs" / radar, work / "obs" / radar)
    link(grid, work / CHILD)
    link(ext, work / ("extpar_" + CHILD))
    link(CONTROL / TUNED, work / ("extpar_" + GRID_NAME))
    for var in ("sst", "sic"):
        link(CONTROL / "out" / (var + ".nc"), work / (var + "_" + GRID_NAME))
        link(sea / (var + ".nc"), work / (var + "_" + CHILD))
    if d03:
        link(inner, work / INNER)
        link(d03 / "external_parameter.nc", work / ("extpar_" + INNER))
        for var in ("sst", "sic"):
            link(d03 / (var + ".nc"), work / (var + "_" + INNER))
    master = (CONTROL / "icon_master.namelist").read_text()
    require(master.count("2022-05-03T00:00:00Z") == 1, "master end time")
    end = 21 if afternoon else 2
    (work / "icon_master.namelist").write_text(
        master.replace("2022-05-03T00:00:00Z", f"2022-05-02T{end:02}:00:00Z"))
    (work / "icon.env").write_bytes((CONTROL / "icon.env").read_bytes())
    (work / "icon.namelist").write_text(namelist(dest, fixed_sst, standalone, layout, d03, afternoon))
    (work / "cycle").write_text(f"2022050200 {60 * end}\n")
    (work / "workers").write_text("24\n" if layout == "pad24" else "12\n")
    work.rename(dest)
    (dest / "PREPARED").touch(exist_ok=False)
    print(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("dest", "grid", "ext", "sea"):
        parser.add_argument(name, type=lambda x: Path(x).resolve())
    parser.add_argument("--afternoon", action="store_true", help="run to 21 UTC with 5 min nest output from noon")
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
