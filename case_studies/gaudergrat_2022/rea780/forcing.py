"""Rebuild one original 780 cycle on Balfrin using the archived Fieldextra templates."""
import argparse
from datetime import datetime, timedelta
import os
from pathlib import Path
from string import Template
import subprocess
import tarfile
import tempfile

from netCDF4 import Dataset, num2date
import numpy as np

ROOT = Path(os.environ["SCRATCH"]) / "icon_hicar/gg_replay_780"
EXP = Path("/users/arpagaus/tst/exp/780")
GRID = EXP / "data/ICON_INPUT/ICON-CH1-EPS"
ARCH = Path("/archive/mch/msopr/arpagaus/REA-L-CH1/780")
TAR = Path("/capstor/store/cscs/c2sm/c2sme/reanalyses_dkrz/ERA5/year2022/ERA5_2022_05.tar")
CH1 = "17643da2-5749-59b6-44d2-54a3cd6e2bc0"
FRAME = "5eefd3b2-66d7-6984-9f4c-308d599a2da0"
TUNED = "external_parameter_icon_grid_0001_R19B08_mch_tuned.nc"
CASES = {"2022050200": 457, "2022050300": 461}


def params(cycle):
    return ARCH / f"2022/{cycle[2:]}/debug/parameters_{CASES[cycle]}"


def stamp(h):
    return f"{h // 24:02d}{h % 24:02d}0000"


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def times(ds, expected):
    t = ds["time"]
    actual = [x.strftime("%Y%m%d%H%M%S") for x in num2date(t[:], t.units)]
    require(actual == [x.strftime("%Y%m%d%H%M%S") for x in expected], (ds.filepath(), actual))


def extract(work, start):
    wanted = {f"2022_05/cas{start + timedelta(hours=h):%Y%m%d%H}.ncz": h for h in range(25)}
    with tarfile.open(TAR, "r:") as tar:
        for item in tar:
            if item.name not in wanted:
                continue
            h = wanted.pop(item.name)
            path = work / ("efsf" + stamp(h))
            with tar.extractfile(item) as source, path.open("xb") as target:
                while chunk := source.read(8 * 1024**2):
                    target.write(chunk)
            require(path.stat().st_size == item.size, path)
            with Dataset(path) as ds:
                times(ds, [start + timedelta(hours=h)])
                require(ds["T"].shape == (1, 98, 224, 544), path)
            if not wanted:
                break
    require(not wanted, wanted)


def fieldextra(work, cycle, sea):
    src, marker, name, threads = (("fieldextra_c", "EOFPREPROC", "surface", 16) if sea
                                  else ("ifs2icon", "EOFI2C", "boundary", 128))
    text = (params(cycle) / src).read_text().split("cat << " + marker)[1]
    text = text.split("\n", 1)[1].split("\n" + marker)[0]
    text = text.replace("$LM_EDIR/ifs-hres-bc/$LM_DATE/", "")
    text = text.replace("$LM_WDIR/$LM_TAG/$LM_LM_COARSE_OUT/", "")
    nml = Template(text).substitute(
        LM_LDIR=EXP / "config/resources", ICON_GDIR_C=GRID,
        LM_NL_ICON_GRID_C="icon_grid_0001_R19B08_mch.nc",
        LM_NL_ICON_GRID_FRAME_C="lateral_boundary.grid.nc",
        NQS_NTHREAD_FLDXTR_C_PREPROC=16, NQS_NTHREAD_FLDXTR_IFS2ICON=128,
        FXTR_READYF_TMPDIR=work / "ready", FXTR_READYF_PREFIX_PURE="ready",
        FXTR_READYF_PREFIX_OTHER="other", LM_F_PPSTOPF="stop",
        LM_NL_HENDE_C=24, LM_NL_INPUT_INCR_C=1)
    (work / f"{name}.nl").write_text(nml + "\n")
    log = work / f"{name}.log"
    with log.open("w") as out:
        subprocess.run([EXP / "abs/fieldextra", f"{name}.nl"], cwd=work, check=True,
                       env=dict(os.environ, OMP_NUM_THREADS=str(threads), OMP_STACKSIZE="128M"),
                       stdout=out, stderr=subprocess.STDOUT)
    report = log.read_text(errors="replace")
    require("Program successfully completed" in report and ", 0 alert raised" in report, log)
    for key in ("diagnostic", "timing"):
        file = work / f"fieldextra.{key}"
        if file.exists():
            file.rename(work / f"{name}.{key}")


def validate(work, start, frames=25):
    with Dataset(GRID / TUNED) as g:
        require(g.uuidOfHGrid.lower() == CH1, "external parameter grid")
        ocean = 1 - g["FR_LAND"][:] - g["FR_LAKE"][:] > 0.001
        for field, lo, hi in [("SST", 265, 315), ("SIC", 0, 1)]:
            with Dataset(work / (field.lower() + ".nc")) as ds:
                times(ds, [start, start + timedelta(days=1)])
                for coord in ("clat", "clon"):
                    delta = ds[coord][:].astype(float) - np.rad2deg(g[coord][:].astype(float))
                    if coord == "clon":
                        delta = (delta + 180.) % 360. - 180.
                    np.testing.assert_allclose(delta, 0., atol=2e-5)
                v = ds[field][:, :][:, ocean]
                require(not np.ma.count_masked(v) and lo <= v.min() <= v.max() <= hi, field)
                print(field, ocean.sum(), float(v.min()), float(v.max()))
    for h in range(frames):
        with Dataset(work / f"lbff{stamp(h)}.nc") as ds:
            times(ds, [start + timedelta(hours=h)])
            require(ds.uuidOfHGrid.lower() == FRAME, "frame UUID")
            shapes = dict(GEOP_ML=(86928,), LNPS=(1, 86928), VN=(1, 98, 133496),
                          hyai=(99,), hybi=(99,), hyam=(98,), hybm=(98,))
            for key in ("T", "QV", "QC", "QI", "QR", "QS"):
                shapes[key] = (1, 98, 86928)
            for key, shape in shapes.items():
                v = ds[key][:]
                require(v.shape == shape and not np.ma.count_masked(v)
                        and np.isfinite(v).all(), (h, key, v.shape))
                if key == "T":
                    require(120 < v.min() < v.max() < 350, (h, key))
                if key == "LNPS":
                    require(10 < v.min() < v.max() < 12, (h, key))
    print(frames, "frames verified", start)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cycle", choices=CASES)
    args = parser.parse_args()
    cycle = args.cycle
    start = datetime.strptime(cycle, "%Y%m%d%H")
    dest = ROOT / cycle
    require(not dest.exists(), dest)
    work = Path(tempfile.mkdtemp(prefix=f".{cycle}-", dir=ROOT))
    print(work, flush=True)
    (work / "ready").mkdir()
    extract(work, start)
    print("25 ERA5 inputs validated", flush=True)
    fieldextra(work, cycle, True)
    fieldextra(work, cycle, False)
    validate(work, start)
    # Fieldextra's generated paths are recorded for provenance only.
    work.rename(dest)
    (dest / "READY").touch(exist_ok=False)


if __name__ == "__main__":
    main()
