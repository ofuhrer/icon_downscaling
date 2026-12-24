"""Check the full set of parent streams through two hours, excluding creation times."""
from pathlib import Path
import sys

from check_case import compare_grib


def compare(control, nest):
    for run in (control, nest):
        if not (run / "FINISHED").is_dir():
            raise ValueError(run)
    files = []
    for minute in range(0, 121, 10):
        tag = f"00{minute // 60:02}{minute % 60:02}00"
        for stream in (["lffm", "lfff"] if minute % 60 == 0 else ["lffm"]):
            for suffix in ("", "p", "z"):
                files.append(stream + tag + suffix)
    files.append("lfff00000000c")
    total = differences = 0
    for name in files:
        count, different = compare_grib(control / "out" / name, nest / "out" / name)
        if count == 0:
            raise ValueError(name)
        total += count
        differences += different
    print(len(files), "files", total, "records", differences, "differences outside creation times")
    return differences == 0


if __name__ == "__main__":
    sys.exit(0 if compare(Path(sys.argv[1]), Path(sys.argv[2])) else 1)
