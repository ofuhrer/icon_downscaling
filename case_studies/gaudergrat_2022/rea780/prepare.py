"""Render isolated CH1 input directories from the actual daily 780 templates."""
import argparse
from datetime import datetime, timedelta
import os
from pathlib import Path
import re
import subprocess
import tempfile

from forcing import ARCH, CASES, EXP, GRID, ROOT, TUNED, params, require, stamp

IC = ROOT.parent / "data/rea_l_780_20220502-03"
GRID_NAME = "icon_grid_0001_R19B08_mch.nc"
RAD_NAME = "icon_grid_0001_R19B08_mch.parent.nc"
FRAME_NAME = "lateral_boundary.grid.nc"
FILES = [GRID_NAME, RAD_NAME, FRAME_NAME, TUNED, "dict.output.mch", "map_file.ana",
         "map_file.latbc", "radar_dict_file.dat", "rrtmg_lw.nc", "rrtm_cldopt.nc", "ecrad_data"]


def link(file, target):
    require(file.exists(), file)
    target.symlink_to(file)


def prepare(cycle, minutes, dest, pilot=None):
    start = datetime.strptime(cycle, "%Y%m%d%H")
    end = start + timedelta(minutes=minutes)
    tomorrow = start + timedelta(days=1)
    inputs = IC / cycle
    require(pilot is None or minutes == 20, "alternate forcing only for startup tests")
    forcing = ROOT / cycle if pilot is None else pilot.resolve()
    require((IC / "READY").is_file() and (forcing / "READY").is_file(), "missing input marker")
    require(not dest.exists(), dest)
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=inputs, check=True)
    work = Path(tempfile.mkdtemp(prefix=".staging-", dir=dest.parent))
    (work / "ready").mkdir()
    (work / "out").mkdir()
    (work / "obs").mkdir()
    for name in FILES:
        link(GRID / name, work / name)
    for name in ("lff" + cycle, "snow_ana_inc"):
        link(inputs / name, work / "out" / name)
    for name in ("sst.nc", "sic.nc"):
        link(forcing / name, work / "out" / name)
    for hour in range(2 if minutes == 20 else 25):
        require((forcing / f"lbff{stamp(hour)}.nc").is_file(), hour)
    radar = f"radardata_{cycle}.grib"
    link(ARCH / "2022" / cycle[2:] / "obs" / radar, work / "obs" / radar)
    for name in ("icon", "icon.sh"):
        link(EXP / "abs" / name, work / name)
    # The original emme ecCodes definitions live under inn on current Balfrin.
    env = (EXP / "abs/icon.env").read_text().replace("/oprusers/osm/opr.emme/",
                                                     "/oprusers/osm/opr.inn/")
    for path in re.search(r"ECCODES_DEFINITION_PATH=(.*)", env)[1].split(":"):
        require(Path(path).is_dir(), path)
    (work / "icon.env").write_text(env)
    values = dict(ICON_NAMELIST="icon.namelist",
                  ICON_START_DATE=start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                  ICON_END_DATE=end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                  NQS_NIOICON_C=2, NQS_NPFICON_C=1, LM_NL_EXTPAR_FILE_C=TUNED,
                  ICON_OUT_PATH=dest / "out", LM_INI=cycle,
                  LM_NL_ICON_GRID_C=GRID_NAME, LM_NL_ICON_GRID_RAD_C=RAD_NAME,
                  LM_NL_ICON_GRID_FRAME_C=FRAME_NAME, ICON_LBC_INCR=3600,
                  ICON_LBC_PATH=forcing, LM_WDIR=dest.parent, LM_TAG=dest.name,
                  LM_LM_COARSE_OUT="out", LM_OBS="obs", EPSSIZE=1, EPSMEM=0)
    for label, fmt in [("YYYY", "%Y"), ("MM", "%m"), ("DD", "%d"), ("ZZ", "%H")]:
        values["LM_" + label] = start.strftime(fmt)
        values["LM_" + label + "p24"] = tomorrow.strftime(fmt)
    template = (params(cycle) / "icon_c").read_text()
    blocks = re.findall(r"^cat > .*? << EOF\n(.*?)^EOF$", template, re.M | re.S)
    require(len(blocks) == 2, "expected master and atmospheric namelists")
    for name, block in zip(("icon_master.namelist", "icon.namelist"), blocks):
        text = re.sub(r"\{\{(\w+)\}\}", lambda m: str(values[m[1]]), block)
        require("{{" not in text and "$" not in text, name)
        (work / name).write_text(text)
    (work / "cycle").write_text(f"{cycle} {minutes}\n")
    work.rename(dest)
    (dest / "PREPARED").touch(exist_ok=False)
    print(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cycle", choices=CASES)
    parser.add_argument("--minutes", type=int, choices=(20, 1440), default=1440)
    parser.add_argument("--pilot", type=Path, help="validated two-frame forcing directory")
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    prepare(args.cycle, args.minutes, args.directory.resolve(), args.pilot)
