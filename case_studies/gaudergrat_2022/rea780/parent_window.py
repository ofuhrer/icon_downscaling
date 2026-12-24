"""Distinguish worker-count drift from a change in a one-way parent."""
from pathlib import Path
import argparse

import numpy as np

from check_case import sample
from verify import fields


def window(run, reference, exact, subset):
    cycle, duration = (run / "cycle").read_text().split()
    assert (reference / "cycle").read_text().split()[0] == cycle
    for folder in (run, reference):
        assert (folder / "FINISHED").is_dir()
    date = cycle[:8]
    start = int(duration)//60 - 9
    for name in ["lff"+cycle, "snow_ana_inc", "sst.nc", "sic.nc"]:
        assert (run / "out" / name).samefile(reference / "out" / name)
    assert (run / "obs" / f"radardata_{cycle}.grib").samefile(
        reference / "obs" / f"radardata_{cycle}.grib")
    total = different = 0
    if subset:
        region = np.load(subset)
    for hour in [1, *range(start, start+10)]:
        pair = []
        for folder in (run, reference):
            file = folder / "out" / f"lffm00{hour:02d}0000"
            values = fields(file, date + f"{hour:02d}00")
            values.update({f"{k}_{lev}": v for (_, k, lev), v in sample(file, int(date), [hour]).items()})
            pair.append(values)
        for key, v in sorted(pair[0].items()):
            delta = abs(v - pair[1][key])
            assert np.isfinite(delta).all()
            total += len(v)
            different += np.count_nonzero(delta)
            print(hour, key, np.count_nonzero(delta), delta.mean(), delta.max(), flush=True)
        if subset:
            for lev in ["10M", "80", "77", "70"]:
                u, v = [pair[0][k+"_"+lev] - pair[1][k+"_"+lev] for k in ["U", "V"]]
                delta = np.hypot(u, v)
                print("vector", hour, lev, len(region), delta.mean(), delta[region].mean(),
                      delta[region].max(), delta[region[0]], flush=True)
    print("D01", cycle, different, "of", total, "unequal")
    if exact and different:
        raise ValueError("matched-layout parent differs")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("reference", type=Path)
    p.add_argument("--subset", type=Path, help="CH1 indices sorted by distance")
    p.add_argument("--exact", action="store_true")
    window(**vars(p.parse_args()))
