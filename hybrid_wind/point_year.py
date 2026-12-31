"""Station-level reference runs for the independent year. No gridded predictions."""

from pathlib import Path
import os
import sys
from time import monotonic

import numpy as np

from .boundary import GRID
from .daily import sealed
from .holdout import MODEL, PLAN, station_control
from .portable import Frozen
from .produce import digest
from .reconcile import calendar
from .replay import save

CALENDAR = "378f9e6d4d6a0624bd04de4a64d723abbe8a8326671ce37c931eef33a847973b"
PLANS = {2019: PLAN, 2023: "2d77b93c01ceac756250afbebe511ccd05b2d496e4899f4299945120152c44f1"}
PILOT = ("01-01", "04-01", "07-01", "10-01", "12-31")


def prepare(root, year=2019):
    months = root / "calendar-0494f83/months"
    manifest = months / "days.jsonl"
    plan = root / f"quality-reserved-747e56d/plan-{year}.npz"
    if year not in PLANS or digest(plan) != PLANS[year] or digest(manifest) != CALENDAR:
        raise ValueError("unexpected evaluation design")
    entries = {
        a["stations"]: a["stations_sha"]
        for a in calendar(manifest)
        if a["begin"].startswith(f"{year}-")
    }
    if len(entries) != 12:
        raise ValueError("incomplete year")
    data = []
    dates = []
    with np.load(plan) as p:
        rows = np.concatenate(selection(p["ending_utc"], "year", year))
        np.testing.assert_array_equal(rows, np.flatnonzero(p["margin"]))
        if p["good"][~p["margin"]].any():
            raise ValueError("overlap in verification plan")
        for name, sha in sorted(entries.items()):
            path = months / name
            if digest(path) != sha or not path.with_suffix(".npz.ready").is_file():
                raise ValueError("unverified month")
            with np.load(path) as m:
                np.testing.assert_array_equal(m["ids"], p["context"])
                if set(m["ids"]) & set(m["excluded"]) or not set(p["ids"]) <= set(m["excluded"]):
                    raise ValueError("invalid split")
                data.append(m["y"])
                dates.append(m["ending_utc"])
        y = np.concatenate(data)
        np.testing.assert_array_equal(np.concatenate(dates), p["ending_utc"])
        np.testing.assert_array_equal(np.isfinite(y[:, p["buffered"]]).sum(1), p["count"])
        save(
            Path("inputs.npz"),
            ids=p["ids"],
            ending_utc=p["ending_utc"],
            context=p["context"],
            y=y,
            buffered=p["buffered"],
            plan_sha=PLANS[year],
            calendar_sha=CALENDAR,
        )


def selection(ends, mode, year=2019):
    if year not in PLANS:
        raise ValueError("unknown evaluation year")
    expected = np.arange(f"{year}-01-01T01", f"{year + 1}-01-01T01", dtype="datetime64[h]")
    np.testing.assert_array_equal(ends, expected)
    start = ends - np.timedelta64(1, "h")
    # The last 2023 interval overlaps training and its neighbour uses a forward predictor.
    if year == 2023:
        start = start[:-2]
    if mode == "pilot":
        days = np.array([f"{year}-{day}" for day in PILOT], dtype="datetime64[D]")
        return [np.flatnonzero(np.isin(start.astype("datetime64[D]"), days))]
    if mode != "year":
        raise ValueError("unknown sample")
    months = start.astype("datetime64[M]")
    return [np.flatnonzero(months == m) for m in np.unique(months)]


def run(root, path, mode, *, buffered_only=False):
    geo = root / "sek2020_v1/grid.npz"
    model = root / "hybrid-27e992e" / (MODEL + ".npz")
    sha = digest(path)
    if digest(geo) != GRID or sha != os.environ["INPUT_SHA"] or digest(model) != MODEL:
        raise ValueError("source mismatch")
    gp = Frozen(model)
    with np.load(geo) as g, np.load(path) as p:
        year = int(str(p["ending_utc"][0])[:4])
        if year not in PLANS or p["plan_sha"] != PLANS[year] or p["calendar_sha"] != CALENDAR:
            raise ValueError("unrecognized station conditions")
        ids = p["ids"]
        use = np.isin(g["sites"], ids)
        np.testing.assert_array_equal(g["sites"][use], ids)
        coords = dict(ids=ids, excluded=g["sites"], e=g["sx"][use], n=g["sy"][use])
        y, ends = p["y"], p["ending_utc"]
        parts = selection(ends, mode, year)
        chunks = []
        for ix in parts:
            tick = monotonic()
            d = station_control(
                gp,
                coords,
                ends[ix],
                dated=(p["context"], y[ix], p["buffered"]),
                buffered_only=buffered_only,
            )
            if chunks:
                np.testing.assert_array_equal(d["tpi"], chunks[0]["tpi"])
            chunks.append(d)
            print(ends[ix[0]], len(ix), round(monotonic() - tick, 3), flush=True)
        fields = {k: np.concatenate([c[k] for c in chunks]) for k in chunks[0] if k != "tpi"}
        save(
            Path("sample.npz"),
            **coords,
            **fields,
            tpi=chunks[0]["tpi"],
            ending_utc=ends[np.concatenate(parts)],
            model_sha=MODEL,
            plan_sha=PLANS[year],
            inputs=sha,
        )


def compare(data, ref):
    for k in ("ids", "excluded", "e", "n", "model_sha", "tpi"):
        np.testing.assert_array_equal(data[k], ref[k])
    i = np.searchsorted(data["ending_utc"], ref["ending_utc"])
    for k in (
        "ending_utc",
        "obs",
        "station_rea",
        "point_count",
        "mlwind",
        "dated",
        "buffered",
        "dated_count",
        "buffered_count",
        "different",
    ):
        if k in ref:
            np.testing.assert_array_equal(data[k][i], ref[k])
    if "dated" in ref:
        for k in ("observed", "lower", "upper"):
            np.testing.assert_array_equal(data[k][i], ref[k])
    if "context_count" in ref:
        np.testing.assert_array_equal(data["dated_count"][i], ref["context_count"])
    return i


def pilot(folder, refs):
    with np.load(sealed(folder, "sample")) as a:
        expected = selection(
            np.arange("2019-01-01T01", "2020-01-01T01", dtype="datetime64[h]"), "pilot"
        )[0]
        if len(expected) != len(a["ending_utc"]):
            raise ValueError("wrong pilot length")
        rows = []
        for ref in refs:
            with np.load(sealed(ref, "sample")) as b:
                rows.extend(compare(a, b))
        np.testing.assert_array_equal(sorted(rows), np.arange(len(expected)))
        print("matched all pilot hours", len(rows))


if __name__ == "__main__":
    op, *args = sys.argv[1:]
    if op == "prepare":
        prepare(Path(args[0]), int(args[1]) if len(args) > 1 else 2019)
    elif op in ("run", "buffered"):
        run(Path(args[0]), Path(args[1]), args[2], buffered_only=op == "buffered")
    elif op == "pilot":
        pilot(Path(args[0]), list(map(Path, args[1:])))
    else:
        raise ValueError(op)
