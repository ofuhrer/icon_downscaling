"""Inventory logical REA-L keys for bounded UTC blocks without retrieving field values."""

from collections import defaultdict
from datetime import datetime, timedelta
from itertools import product
import json
import os
from pathlib import Path
import re
import sys
from time import monotonic

from preprocessing.hicarprep.icon_atmosphere import FULL_LEVEL_SPECS, HALF_LEVEL_SPECS
from .cycle import schedule
from .predictors import categories, parameter_ids
from .produce import digest

DAY = timedelta(days=1)


def cycles(start, count):
    if not 1 <= count <= 31 or start.hour:
        raise ValueError("need 1 to 31 complete UTC days")
    by_day = defaultdict(lambda: [set(), set(), set()])
    for i in range(count):
        t = start + i * DAY
        for date, (avg, hours) in schedule(t, 24).items():
            by_day[date][0].update(avg)
            by_day[date][1].update(hours)
        by_day[t][2].update(range(0, 1440, 60))
        by_day[t + DAY][2].add(0)
    return sorted(by_day.items())


def groups(times, params):
    avg, hours, endpoints = times
    for label, kind, levels, steps, names in categories(avg, hours):
        if steps:
            yield label, kind, levels, steps, [params[n] for n in names]
    if endpoints:
        for label, specs, steps in [
            ("wind", FULL_LEVEL_SPECS[2:4], endpoints),
            ("vertical", HALF_LEVEL_SPECS[:1], endpoints),
            ("terrain", HALF_LEVEL_SPECS[1:], {0}),
        ]:
            yield label, "ml", range(1, specs[0].levels + 1), steps, [s.param_id for s in specs]


def minutes(s):
    if s.isdigit():
        return 60 * int(s)
    m = re.fullmatch(r"(?:(\d+)h)?(\d+)m", s)
    if not m or int(m[2]) >= 60:
        raise ValueError(f"invalid catalogue step {s}")
    return int(m[1] or 0) * 60 + int(m[2])


def inventory(fdb, day, kind, levels, steps, ids):
    base = {
        "class": "rd",
        "stream": "reanl",
        "expver": "r001",
        "model": "icon-rea-l-ch1",
        "type": "cf",
        "date": day.strftime("%Y%m%d"),
        "time": "0000",
        "levtype": kind,
    }
    req = dict(
        base,
        param=list(map(str, ids)),
        step=[str(x // 60) if x % 60 == 0 else f"{x}m" for x in sorted(steps)],
    )
    if levels:
        req["levelist"] = list(map(str, levels))
    expected = set(product(ids, levels or [None], steps))
    found = {}
    for row in fdb.list(req, keys=True):
        k = row["keys"]
        key = int(k["param"]), int(k["levelist"]) if "levelist" in k else None, minutes(k["step"])
        size = int(row["length"])
        if (
            key not in expected
            or key in found
            or size <= 0
            or any(k.get(name) != value for name, value in base.items())
        ):
            raise ValueError(f"unexpected catalogue record {k}")
        found[key] = size
    return found, sorted(expected - found.keys())


def run(start, count, control):
    import pyfdb

    fdb = pyfdb.FDB()
    params = parameter_ids()
    data = []
    tick = monotonic()
    if control and (start != datetime(2020, 2, 11) or count != 1):
        raise ValueError("expected February control")
    for day, times in cycles(start, count):
        distinct = {}
        for label, kind, levels, steps, ids in groups(times, params):
            found, missing = inventory(fdb, day, kind, levels, steps, ids)
            for key, size in found.items():
                if distinct.setdefault((kind, *key), size) != size:
                    raise ValueError("inconsistent length for repeated key")
            data.append(
                dict(
                    date=str(day.date()),
                    label=label,
                    records=len(found),
                    n_missing=len(missing),
                    missing=missing,
                    bytes=sum(found.values()),
                )
            )
        print(
            day.date(),
            "unique records",
            len(distinct),
            "seconds",
            round(monotonic() - tick, 3),
            flush=True,
        )
    records = sum(d["records"] for d in data)
    size = sum(d["bytes"] for d in data)
    gaps = sum(d["n_missing"] for d in data)
    print("records, bytes including repeated levels, missing", records, size, gaps)
    if control:
        root = Path(os.environ["SCRATCH"]) / "icon_hicar"
        for label in {d["label"] for d in data}:
            block = label in {"wind", "vertical", "terrain"}
            folder = root / ("hybrid/block-6033543" if block else "data/cycle-6033494")
            paths = list(folder.glob(label + "*.grib" if block else "*/" + label + ".grib"))
            if not paths or sum(p.stat().st_size for p in paths) != sum(
                d["bytes"] for d in data if d["label"] == label
            ):
                raise ValueError(f"reference size mismatch {label}")
            print("matched", label, len(paths))
    report = dict(
        begin=start.isoformat(),
        days=count,
        source=Path("sources").read_text().splitlines(),
        groups=data,
        missing=gaps,
        records=records,
        bytes=size,
    )
    tmp = Path("catalogue.partial.json")
    with tmp.open("x") as f:
        json.dump(report, f, sort_keys=True)
    if json.loads(tmp.read_text()) != json.loads(json.dumps(report)):
        raise ValueError("catalogue readback")
    final = Path("catalogue.json")
    os.replace(tmp, final)
    Path("catalogue.json.ready").write_text(digest(final) + "\n")
    if gaps:
        raise ValueError("missing records, see catalogue.json")


if __name__ == "__main__":
    run(datetime.fromisoformat(sys.argv[1]), int(sys.argv[2]), sys.argv[3] == "1")
