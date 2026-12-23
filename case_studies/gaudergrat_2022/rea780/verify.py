"""Compare a startup or full day with the suite's diagnostics and FDB r001."""
from datetime import datetime, timedelta
from pathlib import Path
import subprocess
import sys
import tempfile

import eccodes as ec
import numpy as np

FIELDS = {"U_10M", "V_10M", "PS", "T_2M", "T_G", "H_SNOW"}
ARCH = Path("/archive/mch/msopr/arpagaus/REA-L-CH1/780")


def fields(path, valid):
    result = {}
    with path.open("rb") as stream:
        while (handle := ec.codes_grib_new_from_file(stream)) is not None:
            try:
                name = ec.codes_get(handle, "shortName")
                if name not in FIELDS:
                    continue
                when = "%08d%04d" % (ec.codes_get(handle, "validityDate"),
                                     ec.codes_get(handle, "validityTime"))
                if (when != valid or name in result or
                        ec.codes_get(handle, "numberOfPoints") != 1147980):
                    raise ValueError((path, when, name))
                result[name] = ec.codes_get_values(handle)
            finally:
                ec.codes_release(handle)
    if result.keys() != FIELDS:
        raise ValueError((path, result.keys()))
    return result


def compare(run):
    cycle, duration = (run / "cycle").read_text().split()
    start = datetime.strptime(cycle, "%Y%m%d%H")
    original = ARCH / "2022" / cycle[2:]
    success = True
    for source, name, pattern, per20 in [
        (original / "output/lhn.log.000", "lhn.log", "", 0),
        (next((original / "debug").glob("stdeoJob*.icon_c_000")), "icon.log", "MAXABS VN, W", 600),
    ]:
        with (run / name).open(encoding="latin1") as actual, source.open(encoding="latin1") as ref:
            expected = (line.strip() for line in ref if pattern in line)
            match, count = True, 0
            for line in actual:
                if pattern in line:
                    count += 1
                    if next(expected, None) != line.strip() and match:
                        print(name, "first difference at diagnostic", count)
                        match = False
            if duration == "1440" and next(expected, None) is not None:
                match = False
            if not count or (per20 and count != per20 * int(duration) // 20):
                match = False
            print(name, count, "diagnostic lines, match", match)
            success &= match

    steps = [10, 20]
    if duration == "1440":
        steps.extend(h * 60 for h in (1, 6, 12, 15, 20, 24))
    with tempfile.TemporaryDirectory(dir=run.parent) as work:
        for minutes in steps:
            step = f"{minutes}m" if minutes < 60 else str(minutes // 60)
            req, ref = Path(work) / "req.mars", Path(work) / "ref.grib"
            req.write_text("retrieve,class=rd,stream=reanl,expver=r001,model=icon-rea-l-ch1,type=cf,\n"
                           f"date={cycle[:8]},time=0000,levtype=sfc,"
                           f"param=500027/500029/500011/500000/500045/500010,step={step}\n")
            subprocess.run(["fdb-read", req, ref], check=True, stdout=subprocess.DEVNULL)
            valid = (start + timedelta(minutes=minutes)).strftime("%Y%m%d%H%M")
            stamp = f"{minutes//1440:02d}{minutes//60%24:02d}{minutes%60:02d}00"
            reference = fields(ref, valid)
            replay = fields(run / "out" / ("lffm" + stamp), valid)
            for field in sorted(FIELDS):
                delta = np.abs(replay[field] - reference[field])
                print(valid, field, "unequal cells", np.count_nonzero(delta), "max", delta.max())
                success &= not np.any(delta)
            ref.unlink()
    return success


if __name__ == "__main__":
    sys.exit(0 if compare(Path(sys.argv[1])) else 1)
