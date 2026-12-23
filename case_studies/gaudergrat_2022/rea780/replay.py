"""Check the shared midnight and stage the two independent production cycles."""
from pathlib import Path
import os
import shutil
import subprocess
import tarfile
import tempfile

from netCDF4 import Dataset
import numpy as np

from forcing import ARCH, CASES, EXP, GRID, ROOT, TUNED, require
from prepare import IC, prepare

# Checksums from the verified archive copies, in order of cycle.
INITIAL = {
    "2022050200": ("152353", "f8b6863f2e432059557aaae2ebce2fb4dc0a8edff651817f06d6e7f1180b357c",
                   "e123ba77a8c98d8b5fb53b0c212c485c0a5448efa23edf0a6b1ace72958e5bd6"),
    "2022050300": ("237955", "0727a5603273984ba0c74de1eacb318e4ea219e092f4199a57a311d196967449",
                   "fb1e467066efc106f4d74a5c6a0a50c9e17a858960f1d17f887fc5b734ba0f2f"),
}


def restore():
    """Recreate the initial files if the original scratch allocation has expired."""
    IC.parent.mkdir(exist_ok=True, parents=True)
    stage = Path(tempfile.mkdtemp(dir=IC.parent, prefix=".gg-ic-"))
    for cycle, (job, fg, inc) in INITIAL.items():
        target = stage / cycle
        target.mkdir()
        lff = "lff" + cycle
        source = ARCH / "CYCLING/2022" / lff
        prefix = cycle + "_REAL_780_snowana"
        snow = ARCH / "SNOWANA/2022" / cycle[:8] / f"{prefix}_{job}.tar"
        member = prefix + "/snow_ana_inc.grib"
        with tarfile.open(snow) as tar:
            for stream, name in [(source.open("rb"), lff), (tar.extractfile(member), "snow_ana_inc")]:
                with stream, (target / name).open("xb") as out:
                    shutil.copyfileobj(stream, out, 8 * 1024**2)
                    out.flush()
                    os.fsync(out.fileno())
        (target / "sources.txt").write_text(f"{source}\n{snow}::{member}\n")
        (target / "SHA256SUMS").write_text(f"{fg}  {lff}\n{inc}  snow_ana_inc\n")
        subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=target, check=True)
    stage.rename(IC)
    (IC / "READY").touch(exist_ok=False)


def midnight():
    first, second = (ROOT / cycle for cycle in CASES)
    for folder in first, second:
        require((folder / "READY").is_file(), folder)
    for left, right in [("lbff01000000.nc", "lbff00000000.nc"),
                        ("sst.nc", "sst.nc"), ("sic.nc", "sic.nc")]:
        with Dataset(first / left) as a, Dataset(second / right) as b:
            require(a.variables.keys() == b.variables.keys(), left)
            # Time coordinates are checked in forcing.validate against each cycle's own epoch.
            for key in a.variables.keys() - {"time"}:
                x, y = a[key], b[key]
                timed = x.dimensions[0] == "time"
                x, y = (x[-1], y[0]) if timed else (x[:], y[:])
                np.testing.assert_array_equal(np.ma.getmaskarray(x), np.ma.getmaskarray(y), key)
                np.testing.assert_array_equal(x.filled(0), y.filled(0), key)
            print(left, right, "equal at 2022-05-03 00 UTC")


if __name__ == "__main__":
    midnight()
    if not IC.exists():
        restore()
    checks = {
        EXP / "abs/icon": "da45e3531fb9cda476133ed70f4c07225d735baf4b54d1352ffae97d155667e9",
        EXP / "abs/icon.sh": "ae1a1c59e58cc10c6047b3036541870cb62f3c14278b670d35452c94b0139816",
        GRID / TUNED: "30b3eb5a74b5498a8ba18709cc2a482dbb212f7496d5328836470cf1fd0cb471",
    }
    for cycle, sha in zip(CASES, ["e64e75925b9a545e4cceccb2d757c0a89e0a5a6d6f92784db9e2cd2c90be6f30",
                                 "4b20b2444366e7b3db3d02b1a2532e1016320196b5a5bea4ac1f8a18379fa523"]):
        checks[ARCH / "2022" / cycle[2:] / "obs" / f"radardata_{cycle}.grib"] = sha
    subprocess.run(["sha256sum", "-c", "-"], check=True, text=True,
                   input="".join(f"{sha}  {path}\n" for path, sha in checks.items()))
    for cycle in CASES:
        dest = ROOT / ("replay" + cycle[6:8])
        if not dest.exists():
            prepare(cycle, 1440, dest)
        require((dest / "PREPARED").is_file() and
                (dest / "cycle").read_text() == cycle + " 1440\n", dest)
