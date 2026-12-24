"""Distinguish worker-count drift from a change in a one-way parent."""
from pathlib import Path
import argparse

import numpy as np

from check_case import sample
from verify import fields


def verify_radar(run, reference, cycle):
    original = reference / "obs" / f"radardata_{cycle}.grib"
    current = run / "obs" / original.name
    if not (run / "split").exists():
        assert current.samefile(original)
        return
    from datetime import datetime, timedelta
    import eccodes as ec

    assert (run / "obs" / "full.grib").samefile(original)
    split = int((run / "split").read_text())
    first = datetime.strptime(cycle, "%Y%m%d%H") + timedelta(minutes=split-10)
    # The archive pads individual messages. Compare the entire encoded
    # GRIB messages in sequence, excluding only their inter-record padding.
    from check_case import messages
    start = (split - 10 + 5) // 5 * 2
    continuation = messages(current)
    total = 0
    for index, source in enumerate(messages(original)):
        if index < start:
            continue
        record = next(continuation)
        if index == start:
            assert ec.codes_get(record, "shortName") == "RAD_PRECIP"
            assert ec.codes_get(record, "validityDate") == int(first.strftime("%Y%m%d"))
            assert ec.codes_get(record, "validityTime") == int(first.strftime("%H%M"))
        assert ec.codes_get_message(source) == ec.codes_get_message(record)
        total += 1
    assert next(continuation, None) is None and total == 580 - start
    print("D01 radar suffix matches original from", first)


def window(run, reference, exact, subset, boundary=None):
    cycle, duration = (run / "cycle").read_text().split()
    assert (reference / "cycle").read_text().split()[0] == cycle
    for folder in (run, reference):
        assert (folder / "FINISHED").is_dir()
    date = cycle[:8]
    start = int(duration)//60 - 9
    for name in ["lff"+cycle, "snow_ana_inc", "sst.nc", "sic.nc"]:
        assert (run / "out" / name).samefile(reference / "out" / name)
    verify_radar(run, reference, cycle)
    restart = None
    if (run / "split").exists():
        restart, remainder = divmod(int((run / "split").read_text()), 60)
        assert not remainder and boundary is not None
        rim = np.load(boundary)
        assert rim.shape == (1147980,) and rim.dtype == bool and rim.sum() == 25176
    total = different = 0
    if subset:
        region = np.load(subset)
    for hour in [1, *range(start, start+10)]:
        pair = []
        for folder in (run, reference):
            file = folder / "out" / f"lffm00{hour:02d}0000"
            values = fields(file, date + f"{hour:02d}00")
            first = folder == run
            extra = sample(file, int(date), [hour], restart_hour=restart if first else None)
            values.update({f"{k}_{lev}": v for (_, k, lev), v in extra.items()})
            if first and restart and hour > restart:
                missing = values["T_2M"] == 0
                print(hour, "D01 T_2M zero in boundary rows", missing.sum())
                assert not (missing & ~rim).any()
            pair.append(values)
        for key, v in sorted(pair[0].items()):
            delta = abs(v - pair[1][key])
            assert np.isfinite(delta).all()
            if restart and hour > restart and key in {"U_10M", "V_10M", "T_2M"}:
                delta = delta[~rim]
            total += delta.size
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
    p.add_argument("--boundary", type=Path, help="CH1 refinement rows 1–4 for restart diagnostics")
    p.add_argument("--exact", action="store_true")
    window(**vars(p.parse_args()))
