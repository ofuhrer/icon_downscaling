"""Distinguish missing calendar days from interrupted publication before resuming."""

import argparse
from datetime import datetime
from pathlib import Path

from . import archive_month
from .edges import compare, product, read
from .holdout import MODEL, SOURCE
from .point_year import CALENDAR
from .produce import START, STOP, HOUR, digest
from .reconcile import status
from .retain_holdout import HICAR


def check_layout(folder, accepted, *, month=None):
    """Check the exact layout, including files invisible to a ready-marker scan."""
    if not folder.is_dir():
        raise FileNotFoundError(folder)
    expected = {
        product(folder, day).with_suffix(ext)
        for day in accepted
        for ext in (".nc", ".nc.ready", ".json", ".edges.json", ".edges.json.ready")
    }
    actual = set()
    for p in archive_month.scope(folder, month).rglob("*"):
        if p.is_symlink():
            raise ValueError(f"unexpected link {p}")
        if p.is_file() and p.suffix != ".lock":
            actual.add(p)
    if actual != expected:
        first = min(actual ^ expected)
        raise ValueError(f"partial or unexpected publication at {first}")
    prev = None
    joins = 0
    for day in sorted(accepted):
        edge = read(product(folder, day), day)
        if prev is not None and prev[0] + 24 * HOUR == day:
            compare(prev[1], edge)
            joins += 1
        prev = day, edge
    return joins


def restart(root, plan, *, joint=False, month=None):
    if digest(plan) != CALENDAR:
        raise ValueError("wrong station calendar")
    folder = root / "calendar_pilot_27e992e"
    pending = status(folder, plan, MODEL, SOURCE, HICAR, month=month)
    missing = {datetime.fromisoformat(row["begin"]) for row in pending}
    days = (
        {START + i * 24 * HOUR for i in range((STOP - START) // (24 * HOUR))}
        if month is None
        else set(archive_month.days(month))
    )
    accepted = days - missing
    joins = check_layout(folder, accepted, month=month)
    if month is not None:
        boundary = archive_month.joins(folder, month, accepted)
        print("month only, adjacent joins", month, boundary)
    if joint:
        from .joint_inventory import HISTORY, reconcile_limits

        reconcile_limits(root, HISTORY, accepted, month=month)
    print("verified days, joins, remaining", len(accepted), joins, len(missing))
    if missing:
        print("first missing UTC start", min(missing).isoformat(timespec="hours"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--month", help="check one YYYY-MM and any joins to adjacent months")
    parser.add_argument(
        "--joint", action="store_true", help="require verified limits for every wind day"
    )
    restart(**vars(parser.parse_args()))
