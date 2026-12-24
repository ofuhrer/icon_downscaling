"""Check the lidar windows and the next first guess in a completed 780 replay."""
from datetime import datetime, timedelta
from pathlib import Path
import subprocess
import sys
import tempfile

import eccodes as ec
import numpy as np

from verify import ARCH

HOURS = {"2022050200": (14, 15, 16, 17, 19, 20), "2022050300": (12, 13)}
LEVELS = (70, 77, 80)
EXPECTED = {(v, level) for v in ("U", "V") for level in LEVELS} | {("TOT_PREC", 0)}


def messages(path):
    with path.open("rb") as stream:
        while (handle := ec.codes_grib_new_from_file(stream)) is not None:
            try:
                yield handle
            finally:
                ec.codes_release(handle)


def sample(path, date, hours, *, restart_hour=None):
    result = {}
    for h in messages(path):
        field = ec.codes_get(h, "shortName")
        if field not in ("U", "V", "TOT_PREC"):
            continue
        level = ec.codes_get(h, "level")
        if (field, level) not in EXPECTED:
            continue
        valid = ec.codes_get(h, "validityTime")
        key = (valid // 100, field, level)
        if (valid % 100 or ec.codes_get(h, "validityDate") != date or
                ec.codes_get(h, "dataDate") != date or ec.codes_get(h, "dataTime") != 0 or
                ec.codes_get(h, "numberOfPoints") != 1147980 or key in result):
            raise ValueError((path, key, date, valid))
        if field == "TOT_PREC":
            # ICON relabels the interval at restart even if it retains the accumulator.
            start = restart_hour if restart_hour and valid > restart_hour * 100 else 0
            if (ec.codes_get(h, "stepType") != "accum" or
                    str(ec.codes_get(h, "startStep")) not in {str(start), f"{start*60}m"}):
                raise ValueError(("unexpected precipitation start", path, start))
        result[key] = ec.codes_get_values(h)
    expected = {(hour, v, level) for hour in hours for v, level in EXPECTED}
    if result.keys() != expected:
        raise ValueError((path, expected ^ result.keys()))
    return result


def events(run, cycle, hours):
    date = int(cycle[:8])
    base = ("retrieve,class=rd,stream=reanl,expver=r001,model=icon-rea-l-ch1,type=cf,"
            f"date={date},time=0000,step=" + "/".join(map(str, hours)) + ",")
    with tempfile.TemporaryDirectory(dir=run.parent) as tmp:
        req, ref = Path(tmp) / "case.mars", Path(tmp) / "case.grib"
        req.write_text(base + "levtype=ml,levelist=" + "/".join(map(str, LEVELS)) +
                       ",param=500028/500030\n" + base + "levtype=sfc,param=500041\n")
        subprocess.run(["fdb-read", req, ref], check=True, stdout=subprocess.DEVNULL)
        original = sample(ref, date, hours)
    success = True
    for hour in hours:
        actual = sample(run / "out" / f"lffm00{hour:02d}0000", date, [hour])
        for key, values in sorted(actual.items()):
            diff = np.abs(values - original[key])
            print(cycle, *key, "unequal cells", np.count_nonzero(diff), "max", diff.max())
            success &= not np.any(diff)
    return success


def next_guess(run, cycle):
    tomorrow = datetime.strptime(cycle, "%Y%m%d%H") + timedelta(days=1)
    name = f"lff{tomorrow:%Y%m%d%H}"
    source = ARCH / "CYCLING/2022" / name
    output = run / "out" / name
    total, different = compare_grib(source, output)
    return total == 1166 and different == 0


def compare_grib(source, output):
    name = output.name
    # For these CH1 GRIB2 files, ecCodes grib_dump -O identifies local
    # section 253 octets 9..15 as localCreationDateYear through Second.
    # Require all other bytes, including message order, to be identical.
    total = different = changed_time = 0
    with source.open("rb") as original, output.open("rb") as replay:
        while True:
            header = original.read(16)
            if not header:
                if replay.read(1):
                    raise ValueError("unexpected extra GRIB data")
                break
            if (header[:4] != b"GRIB" or header[7] != 2 or header != replay.read(16)):
                raise ValueError((name, total + 1, "unequal GRIB2 headers"))
            length = int.from_bytes(header[8:16], "big") - 16
            x, y = original.read(length), replay.read(length)
            if len(x) != length or x[-4:] != b"7777" or x[4] != 1:
                raise ValueError((name, total + 1, "invalid archive record"))
            start = int.from_bytes(x[:4], "big")
            if (int.from_bytes(x[start:start+4], "big") != 30 or x[start+4] != 2 or
                    int.from_bytes(x[start+5:start+7], "big") != 253):
                raise ValueError((name, total + 1, "unexpected local section"))
            total += 1
            changed_time += x[start+8:start+15] != y[start+8:start+15]
            if x[:start+8] != y[:start+8] or x[start+15:] != y[start+15:]:
                different += 1
    print(name, total, "records, creation time changed", changed_time,
          "other differences", different)
    return total, different


if __name__ == "__main__":
    run = Path(sys.argv[1])
    cycle, minutes = (run / "cycle").read_text().split()
    if minutes != "1440" or not (run / "FINISHED").is_dir():
        raise ValueError("expected a completed 24 h control")
    fg = next_guess(run, cycle)
    case = events(run, cycle, HOURS[cycle])
    sys.exit(0 if fg and case else 1)
