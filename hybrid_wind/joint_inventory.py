"""Reconcile speed limits with a closed wind inventory using independent source pins."""

from datetime import datetime, timedelta
from pathlib import Path

from .archive_month import days as month_days, scope
from .edges import binding, product
from .envelope_archive import retain
from .joint_product import process
from .produce import START

HISTORY = "calendar_pilot_27e992e"
VERIFY = "pilot_27e992e"
DRIVER = "f65469e637ff37d6060df680b86202393123ecb6"
MANIFEST = "8db92f62499ff7ef6b4ac08b8608eb80702bcfe5021460ae5ebef7c04aeab43d"
TRANSITION = (
    "30d7196eb5ddb703ed8452d82d70a1546db918e6",
    "886ff315721eeef03c0a2731ae5115eb6d9a1754776993f99c81117e041ca763",
)
# Only the original verification pilots can predate the gridded interval requirement.
EARLY = {
    datetime(2019, m, d)
    for m, days in [
        (1, range(1, 8)),
        (3, (31,)),
        (4, (1, 2, 3)),
        (7, (1, 2, 3)),
        (10, (1, 2, 3)),
        (12, (30, 31)),
    ]
    for d in days
}
LEGACY = {HISTORY: {START, START + timedelta(days=1)}, VERIFY: EARLY}
OPTIONAL = EARLY - {datetime(2019, 1, 1)}


def layout(folder, days, *, year=None, month=None):
    """Reject partial transfers, duplicate writers and limits without eligible winds."""
    if year is not None and any(d.year != year for d in days):
        raise ValueError("wrong verification year")
    expected = {folder / d.strftime("%Y/%m/%Y%m%dT00"): d for d in days}
    if month is not None:
        if not days <= set(month_days(month)):
            raise ValueError("wrong interval month")
        folder = scope(folder, month)
    elif year is not None:
        folder = folder / str(year)
    paths = {}
    if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
        raise ValueError(f"unexpected interval root {folder}")
    for p in folder.rglob("*"):
        if p.is_symlink():
            raise ValueError(f"unexpected link {p}")
        if p.is_dir():
            continue
        if p.parent not in expected or not p.is_file():
            raise ValueError(f"unexpected interval file {p}")
        paths.setdefault(expected[p.parent], set()).add(p.name)
    for day, files in paths.items():
        if files - {"envelope.lock"} != {"envelope.nc", "envelope.json", "envelope.nc.ready"}:
            raise ValueError(f"partial or unexpected interval publication for {day.date()}")
    return set(paths)


def reconcile_limits(root: Path, archive, accepted, *, month=None, captures=None):
    """Full NetCDF audit. Run only after wind, predictor and station checks, with writers idle."""
    legacy = accepted & LEGACY[archive]
    found = set()
    for name, expected in [
        ("envelope_8979f58", legacy),
        ("envelope_window_v1", accepted - legacy),
    ]:
        folder = root / name / archive
        if (root / name).is_symlink() or folder.is_symlink():
            raise ValueError(f"unexpected link {folder}")
        found |= layout(folder, expected, year=2019 if archive == VERIFY else None, month=month)
    missing = accepted - found
    required = missing - (OPTIONAL if archive == VERIFY else set())
    if required:
        day = min(required)
        cycle = binding(product(root / archive, day), day)["cycle"]
        mode = "replay" if day in legacy else "bounds"
        raise ValueError(
            f"{len(required)} missing required interval days, first {day.date()} "
            f"needs {mode} from {cycle}. Keep the verified wind"
        )
    for day in sorted(found):
        kwargs = {} if captures is None else {"capture": captures[day]}
        if day in legacy:
            retain(root, archive, day, **kwargs)
        else:
            pins = (
                TRANSITION
                if archive == VERIFY and day == datetime(2019, 4, 4)
                else (DRIVER, MANIFEST)
            )
            process(root, archive, day, *pins, DRIVER, **kwargs)
    print("verified wind and interval days, hours", len(found), 24 * len(found))
    if missing:
        print(
            "earlier wind-only verification days",
            len(missing),
            [str(d.date()) for d in sorted(missing)],
        )
    return found
