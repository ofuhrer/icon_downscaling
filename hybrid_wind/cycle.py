"""Reconstruct a UTC block of hourly MLWind inputs with adjacent wind averages."""

from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
import os
import sys

import numpy as np

from .predictors import retrieve
from .replay import read_messages, save

HOUR = timedelta(hours=1)
MINUTE = timedelta(minutes=1)
START = datetime(2005, 1, 1)


def schedule(start, n):
    if (
        start < START
        or n < 1
        or n > 24
        or start + n * HOUR > datetime(2025, 1, 1)
        or (start - START) % HOUR
    ):
        raise ValueError("invalid interval")
    result = defaultdict(lambda: [[], []])
    # Instantaneous and since-initialisation quantities use the new 00 UTC
    # cycle. The final ten-minute average belongs to the closing cycle.
    for h in range(n + 2):
        t = start + h * HOUR
        if t != START:
            base = (t - MINUTE).replace(hour=0, minute=0)
            end = (t - base) // MINUTE
            result[base][0].extend(range(end - 50, end + 1, 10))
        if 0 < h <= n:
            result[t.replace(hour=0)][1].append(60 * t.hour)
    return dict(result)


def regimes(path, ends):
    keys = [t.strftime("%Y%m%d_") + f"{3 * (t.hour // 3):02d}" for t in ends]
    wanted = set(keys)
    rows = {}
    with path.open() as f:
        for line in f:
            tokens = line.split()
            if len(tokens) >= 2 and tokens[1] in wanted:
                if tokens[1] in rows or len(tokens) != 9:
                    raise ValueError("invalid regime table")
                rows[tokens[1]] = tokens[2:]
    if set(rows) != wanted:
        raise ValueError("missing weather regime")
    return {
        "WRI_" + k: v
        for k, v in zip(
            "AT ZO ScTr AR EuBL ScBL GL".split(), np.asarray([rows[k] for k in keys], dtype="f4").T
        )
    }


def fetch(start, n):
    for date, (averages, hours) in schedule(start, n).items():
        folder = Path(date.strftime("%Y%m%d"))
        print("cycle", date, len(averages), len(hours), flush=True)
        folder.mkdir()
        os.chdir(folder)
        try:
            retrieve(date, averages, hours)
        finally:
            os.chdir("..")


def reconstruct(start, n, weights, wri):
    from .produce import digest

    with np.load(weights) as f:
        ids, ix, w = f["ids"], f["ix"], f["w"]
    data = defaultdict(dict)
    dates, hashes = [], []
    for date, (av, hours) in schedule(start, n).items():
        folder = Path(date.strftime("%Y%m%d"))
        if not (folder / "input.ready").exists():
            raise ValueError("unpublished input")
        day, fields = read_messages(folder, ix, w)
        if day != folder.name or len(fields) != 2 * bool(av) + 24 * bool(hours):
            raise ValueError((day, folder, len(fields)))
        dates.append(day)
        hashes.append(digest(folder / "input.json"))
        for key, d in fields.items():
            avg = key.endswith("_AV")
            expected = av if avg else hours
            if sorted(d) != expected:
                raise ValueError((key, sorted(d)))
            stride = 6 if avg else 1
            for i in range(0, len(expected), stride):
                steps = expected[i : i + stride]
                t = date + steps[-1] * MINUTE
                if t in data[key]:
                    raise ValueError("duplicate timestamp")
                data[key][t] = np.mean([d[m] for m in steps], axis=0).astype("f4")
    ends = [start + i * HOUR for i in range(1, n + 1)]
    out = {key: np.stack([d[t] for t in ends]) for key, d in data.items()}
    for suffix in ("10M", "10M_AV", "ml71", "ml80", "pl700", "pl850"):
        out["NWP_WSPEED_" + suffix] = np.hypot(out["NWP_U_" + suffix], out["NWP_V_" + suffix])
    for name, dt in (("p1h", -HOUR), ("m1h", HOUR)):
        times = [max(START + HOUR, t + dt) for t in ends]
        out["NWP_WSPEED_" + name + "_10M_AV"] = np.stack(
            [np.hypot(data["NWP_U_10M_AV"][t], data["NWP_V_10M_AV"][t]) for t in times]
        )
    h = np.array([t.hour for t in ends])
    out.update(
        regimes(wri, ends),
        TIME_sin_hourofday=np.sin(h).astype("f4"),
        TIME_cos_hourofday=np.cos(h).astype("f4"),
    )
    if any(not np.isfinite(a).all() for a in out.values()):
        raise ValueError("invalid reconstructed field")
    save(
        Path("cycle.npz"),
        ids=ids,
        ending_utc=np.asarray(ends, dtype="datetime64[s]"),
        lag_fill=np.array([t == START + HOUR for t in ends], dtype="i1"),
        days=dates,
        inputs=hashes,
        weights=digest(weights),
        **out,
    )
    print("reconstructed", len(out), ends[0], ends[-1], len(ids), len(ix), flush=True)


if __name__ == "__main__":
    start = datetime.fromisoformat(sys.argv[2])
    n = int(sys.argv[3])
    if sys.argv[1] == "fetch":
        fetch(start, n)
    elif sys.argv[1] == "decode":
        reconstruct(
            start,
            n,
            Path("weights.npz"),
            Path(os.environ["SEK_INPUT"]) / "external/wri/WRI_projections.txt",
        )
    else:
        raise SystemExit("expected fetch or decode")
