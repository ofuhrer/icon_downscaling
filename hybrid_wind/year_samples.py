"""Rebuild the frozen 2019 verification from closed daily products, independently of scratch."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import re

import numpy as np

from . import archive_month
from .audit import inspect, spans
from .daily import sealed
from .edges import compare, product, read
from .holdout import MODEL, PLAN, SOURCE
from .point_year import CALENDAR
from .produce import HOUR, digest
from .publish import write_text
from .reconcile import calendar
from .replay import save
from .retain_holdout import HICAR, check_binding, readback
from .window import common

START = datetime(2019, 1, 1)
DATES = [START + i * 24 * HOUR for i in range(365)]
VECTORS = "edf417273dbe318cfc3eac413c977b08747063202870e133580ce386fb211349"


def key(day):
    return day.strftime("%Y/%m/%Y%m%dT%H")


def present(grid, sample):
    """An interrupted publication needs recovery, never a fresh run over the same day."""
    paths = [
        grid.with_suffix(k)
        for k in (".nc", ".nc.ready", ".json", ".edges.json", ".edges.json.ready")
    ]
    paths += [sample / k for k in ("sample.npz", "sample.npz.ready", "sample.sha256", "sources")]
    missing = [p for p in paths if not p.is_file()]
    if not missing:
        return True
    if len(missing) != len(paths):
        raise ValueError(f"incomplete publication for {grid.name}, missing {missing}")
    return False


class StationBounds:
    """Collect only the cells already verified against the daily wind sample."""

    def __init__(self, indices, sample):
        self.indices = indices
        self.ids = sample["ids"]
        self.ends = sample["ending_utc"]
        self.hours = []

    def __call__(self, hour, codes, signature, sha):
        from .envelope import STEP, FILL

        if hour != len(self.hours) or hour >= 24:
            raise ValueError("unexpected interval hour")
        if hour == 0:
            self.signature, self.sha = signature, sha
        if (self.signature, self.sha) != (signature, sha):
            raise ValueError("different interval source")
        j, i = self.indices
        cells = codes[:, j, i]
        if cells.shape != (2, len(self.ids)) or (cells == FILL).any():
            raise ValueError("missing station limits")
        self.hours.append(cells * STEP)

    def write(self, folder, sample, wind):
        if len(self.hours) != 24 or json.loads(self.signature)["product"] != wind:
            raise ValueError("incomplete or unbound interval day")
        folder.mkdir(parents=True, mode=0o700)
        out = folder / "bounds.npz"
        save(
            out,
            bounds=np.stack(self.hours, axis=1),
            ids=self.ids,
            ending_utc=self.ends,
            sample=sample,
            wind=wind,
            signature=self.signature,
            envelope=self.sha,
        )
        write_text(out.with_suffix(".sha256"), digest(out) + "  bounds.npz\n")


def inventory(root, plan, *, joint=False, month=None, station_bounds=False):
    if station_bounds and not joint:
        raise ValueError("station limits require --joint")
    captures = {} if station_bounds else None
    if digest(plan) != CALENDAR:
        raise ValueError("wrong calendar")
    rows = {r["begin"]: r for r in calendar(plan)}
    grids, samples = root / "pilot_27e992e", root / "holdout_27e992e"
    found = {}
    previous = None
    identity = None
    joins = 0
    dates = DATES if month is None else archive_month.days(month)
    if dates[0].year != 2019:
        raise ValueError("expected a 2019 month")
    grid_scope, sample_scope = (
        folder / "2019" if month is None else archive_month.scope(folder, month)
        for folder in (grids, samples)
    )
    for day in dates:
        grid, folder = product(grids, day), samples / key(day)
        if not present(grid, folder):
            previous = None
            continue
        edge = read(grid, day)
        record = json.loads(grid.with_suffix(".json").read_text())
        meta, ident = inspect(grid)
        fixed = (
            ident,
            meta["inputs"][0],
            *meta["inputs"][-3:],
            record["terrain_sha256"],
            record["exposure_sha256"],
        )
        if identity is None:
            identity = fixed
        row = rows[day.isoformat(timespec="hours")]
        counts = meta["context_count"]
        if (
            fixed != identity
            or ident[:2] != (SOURCE, HICAR)
            or record["grid_sha256"] != ident[2]
            or record["station_sha256"] != row["stations_sha"]
            or (min(counts), max(counts)) != (row["min_reports"], row["max_reports"])
        ):
            raise ValueError(f"wrong grid or calendar for {day}")
        if previous is not None:
            compare(previous[0], edge)
            common(previous[1], (meta, ident), day)
            joins += 1
        previous = edge, (meta, ident)
        path = sealed(folder, "sample")
        src = (folder / "sources").read_text().splitlines()
        with np.load(path) as sample:
            check_binding(day, src, sample, record, meta)
            indices = readback(grid, sample)
            if station_bounds:
                captures[day] = StationBounds(indices, sample)
        found[key(day)] = [digest(path), record["sha256"]]
    accepted = {day for day in dates if key(day) in found}
    for pattern, marker, expected in [
        (
            grid_scope,
            "*.nc.ready",
            {product(grids, d).with_suffix(".nc.ready") for d in accepted},
        ),
        (
            sample_scope,
            "sample.npz.ready",
            {samples / key(d) / "sample.npz.ready" for d in accepted},
        ),
    ]:
        if set(pattern.rglob(marker)) != expected:
            raise ValueError("unexpected publication outside daily layout")
    if not found:
        raise ValueError("no verified products")
    if month is not None:
        print("month only, adjacent joins", month, archive_month.joins(grids, month, accepted))
    if joint:
        from .joint_inventory import VERIFY, reconcile_limits

        verified = reconcile_limits(root, VERIFY, accepted, month=month, captures=captures)
        if station_bounds:
            for day in sorted(verified):
                captures[day].write(Path("bounds") / key(day), *found[key(day)])
            print("archived lower and upper pairs", len(verified) * 24 * 48)
    print("days, joins, matched grid values", len(found), joins, 3456 * len(found))
    missing = np.repeat([key(d) not in found for d in dates], 24)
    print("missing UTC intervals", spans(missing, dates[0]))
    out = Path("selection.json")
    write_text(out, json.dumps(found, sort_keys=True, indent=2) + "\n")
    write_text(out.with_suffix(".json.ready"), digest(out) + "\n")
    print(out.name, digest(out))


def manifest(file):
    if file.with_suffix(".json.ready").read_text().strip() != digest(file):
        raise ValueError("damaged selection")
    found = json.loads(file.read_text())
    if not found or sorted(found) != [key(d) for d in DATES if key(d) in found]:
        raise ValueError("unknown dates")
    for pair in found.values():
        if (
            not isinstance(pair, list)
            or len(pair) != 2
            or not all(re.fullmatch("[a-f0-9]{64}", k) for k in pair)
        ):
            raise ValueError("invalid digests")
    return found


def available(file):
    """Describe every verified day once, including disjoint windows."""
    found = manifest(file)
    return [(d, *found[key(d)]) for d in DATES if key(d) in found]


def added(file, prior):
    """Only include new UTC days, after checking all existing hash pairs."""
    old, current = manifest(prior), manifest(file)
    if not old.items() < current.items():
        raise ValueError("expected a strict extension with unchanged earlier products")
    extra = current.keys() - old.keys()
    return [(d, *current[key(d)]) for d in DATES if key(d) in extra]


def select(file, start, days):
    found = manifest(file)
    if start not in DATES or not 1 <= days <= 365:
        raise ValueError("invalid 2019 window")
    result = DATES[DATES.index(start) :][:days]
    if len(result) != days or any(key(d) not in found for d in result):
        raise ValueError("missing daily verification")
    return [(d, *found[key(d)]) for d in result]


OFFSETS = {
    "first": (0,),
    "second": (1,),
    "both": (0, 1),
    "third": (2,),
    "three": (0, 1, 2),
    "fourth": (3,),
    "four": (0, 1, 2, 3),
    "fifth_sixth": (4, 5),
    "six": tuple(range(6)),
    "seventh_eighth": (6, 7),
    "eight": tuple(range(8)),
}


def quarters(file, part):
    """Use fixed, disjoint daily offsets from the first day of each quarter."""
    starts = [datetime(2019, month, 1) for month in (1, 4, 7, 10)]
    offsets = OFFSETS[part]
    return [select(file, day + i * 24 * HOUR, 1)[0] for day in starts for i in offsets]


def hour_rows(selected):
    dates = [d for d, _, _ in selected]
    if not dates or dates != sorted(set(dates)) or any(d not in DATES for d in dates):
        raise ValueError("expected ordered unique 2019 days")
    return np.concatenate([(d - START) // HOUR + np.arange(24) for d in dates])


def compare_quarter_prefix(previous, joined, days):
    """Every field from the preceding quarterly sample must be unchanged."""
    hours = days * 96
    baseline = {3: 2, 4: 3, 6: 4, 8: 6}.get(days)
    if (
        baseline is None
        or set(previous) != set(joined)
        or len(previous["ending_utc"]) != baseline * 96
        or len(joined["ending_utc"]) != hours
    ):
        raise ValueError("wrong coverage")
    take = np.arange(hours).reshape(4, -1)[:, : baseline * 24].ravel()
    for name, values in joined.items():
        values = np.asarray(values)  # plan_sha is a scalar string until serialized.
        expected = values[take] if values.ndim and len(values) == hours else values
        np.testing.assert_array_equal(previous[name], expected)


def verify(root, samples, selected, *, quarterly=False, irregular=False):
    # The Balfrin solver environment runs only inventory and omits pandas.
    import pandas as pd
    from .annual import check_folders, join
    from .holdout_score import assemble, score
    from .vector_reference import POINT, compare_reports

    sl = hour_rows(selected)
    h = root / "hybrid"
    plan = h / "quality-reserved-747e56d/plan-2019.npz"
    vectors = h / "year-vector-d626002/vector_year.npz"
    point = sealed(h / "point_year-6033949", "sample")
    if (digest(plan), digest(vectors), digest(point)) != (PLAN, VECTORS, POINT):
        raise ValueError("wrong independent controls")
    data, files = [], []
    with np.load(plan) as p, np.load(vectors) as ref, np.load(point) as g:
        np.testing.assert_array_equal(p["ids"], g["ids"])
        np.testing.assert_array_equal(p["ids"][p["smn"]], ref["ids"])
        for day, sha, grid in selected:
            folder = samples / key(day)
            month = "6033974_1" if day.month == 1 else f"6033992_{day.month}"
            obs = h / ("vector_month-" + month)
            if digest(sealed(folder, "sample")) != sha:
                raise ValueError(f"wrong extract for {day}")
            d = assemble(root, plan, folder, obs)
            if (
                d["product_sha"] != grid
                or d["observations_sha"] != ref["month_sha"][day.month - 1]
                or d["source"] != SOURCE
                or d["model_sha"] != MODEL
            ):
                raise ValueError(f"wrong product or observations for {day}")
            data.append(d)
            files.append((folder.resolve(), obs.resolve()))
        ends = p["ending_utc"][sl]
        joined = join(data, ends, p["good"][sl])
        for control in [ref, g]:
            np.testing.assert_array_equal(ends, control["ending_utc"][sl])
        np.testing.assert_array_equal(joined["measured"][:, p["smn"]], ref["measured"][sl])
        for k in ["mlwind", "station_rea"]:
            np.testing.assert_array_equal(joined[k], g[k][sl])
        np.testing.assert_array_equal(joined["obs"], np.where(p["good"][sl], g["obs"][sl], np.nan))
        if quarterly and len(selected) in (12, 16, 24, 32):
            days = len(selected) // 4
            folder, sha = {
                3: (
                    "quarter-6034739-both-be98844",
                    "c9bef7aa6af99c0e339ed15badfdf54703272c56ff7a2bb950cd28c30f6a68e2",
                ),
                4: (
                    "q72-6034987-three-f6a1824",
                    "11eeaa9b2a7c323e17731839b0ba8501a76ec77aa9e673bc0d72c709ccd00718",
                ),
                6: (
                    "q96-6035102-four-9426e48",
                    "3188ae486af8fae89deb140078109b571b8a6593230643e9ee4c30858644c0ef",
                ),
                8: (
                    "q144-6035149-six-d6f271c",
                    "6d49e13af2cbd634b192db490d706cfb3f67da5f409ce09d9ee8ea6e8a2d7078",
                ),
            }[days]
            overlap = h / folder / "paired.npz"
            if digest(overlap) != sha:
                raise ValueError("wrong quarterly baseline")
            with np.load(overlap) as previous:
                compare_quarter_prefix(previous, joined, days)
                print("exact overlap, days", len(previous["ending_utc"]) // 24)
        if quarterly and selected[0][0] == START:
            original = h / "quarter-a7e3f15/quarter.npz"
            if (
                digest(original)
                != "d16c4c2cebf7586ff46b1d97eeceecd45613026899903c7e7c4f8188ed5a3a6b"
            ):
                raise ValueError("wrong first-day reference")
            first = [d for d, (date, _, _) in zip(data, selected) if date.day == 1]
            ix = hour_rows([r for r in selected if r[0].day == 1])
            check = join(first, p["ending_utc"][ix], p["good"][ix])
            with np.load(original) as ref_days:
                if set(check) != set(ref_days.files):
                    raise ValueError("different quarterly fields")
                for k, value in check.items():
                    if k != "measured":
                        np.testing.assert_array_equal(value, ref_days[k])
                difference = compare_reports(check["measured"], ref_days["measured"])
            print("exact first-day predictions and speeds, max measured vector delta", difference)
        if quarterly or irregular:
            from .quarter_scores import by_site, contrasts

            sites = by_site(joined, g, p["good"], irregular=irregular)
    print("verified calendar, observations and controls", selected[0][0], len(selected))
    if len(selected) == 365:
        frame = pd.DataFrame(files, columns=["sample", "vectors"]).astype(str)
        check_folders(frame, ends)
        write_text(Path("annual.csv"), frame.to_csv(index=False))
    else:
        save(Path("paired.npz"), **joined)
        score(joined)
        if quarterly or irregular:
            contrasts(joined, irregular=irregular).to_csv("contrasts.csv", index=False, mode="x")
            sites.to_csv("sites.csv", index=False, mode="x")
    return joined


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="mode", required=True)
    a = sub.add_parser("inventory")
    a.add_argument("root", type=Path)
    a.add_argument("calendar", type=Path)
    a.add_argument("--month", help="check one 2019 month and joins to adjacent months")
    a.add_argument("--joint", action="store_true", help="audit limits and report legacy gaps")
    a.add_argument(
        "--station-bounds",
        action="store_true",
        help="save verified station limits during joint readback",
    )
    b = sub.add_parser("verify")
    b.add_argument("root", type=Path)
    b.add_argument("selection", type=Path)
    b.add_argument("samples", type=Path)
    b.add_argument("--start", type=datetime.fromisoformat, default=START)
    b.add_argument("--days", type=int, default=365)
    c = sub.add_parser("quarter")
    c.add_argument("root", type=Path)
    c.add_argument("selection", type=Path)
    c.add_argument("samples", type=Path)
    c.add_argument("part", choices=OFFSETS)
    d = sub.add_parser("available", help="descriptive comparison of all verified days")
    d.add_argument("--episodes", action="store_true")
    d.add_argument("root", type=Path)
    d.add_argument("selection", type=Path)
    d.add_argument("samples", type=Path)
    args = p.parse_args()
    if args.mode == "inventory":
        inventory(
            args.root,
            args.calendar,
            joint=args.joint,
            month=args.month,
            station_bounds=args.station_bounds,
        )
    elif args.mode == "available":
        verify(args.root, args.samples, available(args.selection), irregular=args.episodes)
    elif args.mode == "quarter":
        verify(args.root, args.samples, quarters(args.selection, args.part), quarterly=True)
    else:
        verify(args.root, args.samples, select(args.selection, args.start, args.days))
