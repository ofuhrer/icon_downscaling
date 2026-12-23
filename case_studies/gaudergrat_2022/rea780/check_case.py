"""Check the lidar windows and the next first guess in a completed 780 replay."""
from collections import Counter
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


def sample(path, date, hours):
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
        if field == "TOT_PREC" and (ec.codes_get(h, "stepType") != "accum" or
                                    ec.codes_get(h, "startStep") != 0):
            raise ValueError("expected precipitation since 00 UTC")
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
    identical = subprocess.run(["cmp", "-s", source, output]).returncode
    if identical > 1:
        raise OSError(name)
    print(name, "file bytes identical", not identical)
    if not identical:
        return True

    # Match grid, product definition (including tile and layer), bitmap and
    # packed values, independent of message order and creation timestamps.
    def inventory(path):
        records = Counter()
        for h in messages(path):
            if (ec.codes_get(h, "validityDate") != int(tomorrow.strftime("%Y%m%d")) or
                    ec.codes_get(h, "validityTime") != 0):
                raise ValueError(path)
            records[(ec.codes_get(h, "shortName"),) + tuple(
                ec.codes_get(h, f"md5Section{i}") for i in (3, 4, 5, 6, 7))] += 1
        if sum(records.values()) != 1166:
            raise ValueError((path, sum(records.values())))
        return records

    a, b = inventory(source), inventory(output)
    print(name, "1166 records, unmatched field counts", Counter(k[0] for k in (a - b).elements()))
    return a == b


if __name__ == "__main__":
    run = Path(sys.argv[1])
    cycle, minutes = (run / "cycle").read_text().split()
    if minutes != "1440" or not (run / "FINISHED").is_dir():
        raise ValueError("expected a completed 24 h control")
    fg = next_guess(run, cycle)
    case = events(run, cycle, HOURS[cycle])
    sys.exit(0 if fg and case else 1)
