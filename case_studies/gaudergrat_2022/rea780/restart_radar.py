"""Retain the archived radar stream starting two observation periods before restart."""
from datetime import datetime, timedelta
from pathlib import Path
import argparse
import os

import eccodes as ec


def prepare(run, minute):
    cycle, duration = (run / "cycle").read_text().split()
    if not 90 < minute < int(duration) <= 1260 or minute % 5:
        raise ValueError("expected a five-minute split in the study window")
    midnight = datetime.strptime(cycle, "%Y%m%d%H")
    radar = run / "obs" / f"radardata_{cycle}.grib"
    target = radar.with_name("continuation.grib")
    tmp = target.with_suffix(".partial")
    if not radar.is_symlink() or target.exists():
        raise ValueError("expected an unmodified staging directory")
    first = minute - 10
    with radar.open("rb") as source, tmp.open("xb") as out:
        for t in range(-5, 1441, 5):
            valid = midnight + timedelta(minutes=t)
            for variable in ("RAD_PRECIP", "RAD_QUAL"):
                msg = ec.codes_grib_new_from_file(source)
                if msg is None:
                    raise ValueError(("missing radar", valid, variable))
                try:
                    if (ec.codes_get(msg, "shortName") != variable or
                            ec.codes_get(msg, "validityDate") != int(valid.strftime("%Y%m%d")) or
                            ec.codes_get(msg, "validityTime") != int(valid.strftime("%H%M"))):
                        raise ValueError(("unexpected radar", valid, variable))
                    if t >= first:
                        out.write(ec.codes_get_message(msg))
                finally:
                    ec.codes_release(msg)
        if ec.codes_grib_new_from_file(source) is not None:
            raise ValueError("extra radar record")
    os.replace(tmp, target)
    print("Radar continuation", cycle, first, "through 1440 min", target.stat().st_size, "bytes")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("minute", type=int)
    args = p.parse_args()
    prepare(args.run, args.minute)
