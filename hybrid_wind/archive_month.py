"""Bound restart validation to one UTC month while checking joins to its neighbours."""

from calendar import monthrange
from datetime import datetime, timedelta

from .audit import inspect
from .edges import compare, product, read
from .produce import START, STOP
from .window import common

DAY = timedelta(days=1)


def days(month):
    first = datetime.strptime(month, "%Y-%m")
    if not START <= first < STOP or month != first.strftime("%Y-%m"):
        raise ValueError("expected YYYY-MM in 2005–2024")
    return [first + i * DAY for i in range(monthrange(first.year, first.month)[1])]


def scope(folder, month):
    if month is None:
        return folder
    first = days(month)[0]
    year = folder / first.strftime("%Y")
    selected = year / first.strftime("%m")
    for p in (folder, year, selected):
        if p.is_symlink() or (p.exists() and not p.is_dir()):
            raise ValueError(f"unexpected monthly archive path {p}")
    return selected


def joins(folder, month, accepted):
    """Check both sides when present. Do not count a neighbour as verified coverage."""
    selected = days(month)
    if not accepted <= set(selected):
        raise ValueError("unexpected day outside selected month")
    count = 0
    for inside, other in ((selected[0], selected[0] - DAY), (selected[-1], selected[-1] + DAY)):
        if inside not in accepted or not START <= other < STOP:
            continue
        scope(folder, other.strftime("%Y-%m"))
        path = product(folder, other)
        parts = [
            path.with_suffix(ext)
            for ext in (".nc", ".nc.ready", ".json", ".edges.json", ".edges.json.ready")
        ]
        if any(p.is_symlink() for p in parts):
            raise ValueError(f"unexpected link at {path}")
        if not any(p.exists() for p in parts):
            continue
        if not all(p.is_file() for p in parts):
            raise ValueError(f"partial adjacent publication at {path}")
        left, right = sorted([inside, other])
        a, b = product(folder, left), product(folder, right)
        compare(read(a, left), read(b, right))
        common(inspect(a), inspect(b), right)
        count += 1
    return count
