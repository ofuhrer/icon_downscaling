"""Predeclare two days per month for matched 2019 and 2023 verification."""

import calendar
from datetime import date
import sys

import numpy as np


def draws():
    """Sampling without replacement, independent of station and model outcomes."""
    rng = np.random.default_rng(2019)
    pairs = []
    for month in (2, 5, 8, 11, 1, 4, 7, 10, 3, 6, 9, 12):
        days = rng.choice(calendar.monthrange(2019, month)[1], size=2, replace=False) + 1
        pairs.append([date(2019, month, int(day)).isoformat() for day in days])
    return tuple(zip(*pairs, strict=True))


# Continue the original generator without changing the first eight dates.
# Each batch spans four quarters. Keep the extra January storm outside the sample.
ANNUAL = draws()
WAVES = tuple(row[:4] for row in ANNUAL)
EXTENSION = tuple(row[i : i + 4] for i in (4, 8) for row in ANNUAL)
EIGHT_MONTHS = frozenset(WAVES[0] + WAVES[1] + EXTENSION[0] + EXTENSION[1])
MONTHLY = frozenset(ANNUAL[0] + ANNUAL[1])
REPLICA_BATCHES = tuple(
    tuple("2023" + day[4:] for day in batch) for batch in (*EXTENSION[:2], *WAVES, *EXTENSION[2:])
)
REPLICATION = frozenset(day for batch in REPLICA_BATCHES for day in batch)
REPLICA_INTERIM = frozenset(day for batch in REPLICA_BATCHES[:4] for day in batch)
MINIMUM = "2005-07-24"  # Historical stress test outside the random samples.
# Fill the first week around the existing 4 January draw without resampling.
OPENING = frozenset(date(2019, 1, i).isoformat() for i in range(1, 8)) - MONTHLY
CONTINUOUS = {
    "opening": tuple(date(2019, 1, i).isoformat() for i in range(1, 5)),
    "week": tuple(date(2019, 1, i).isoformat() for i in range(1, 8)),
}
# Reuse the verified first ten days and both existing January draws.
JANUARY = tuple(date(2019, 1, i).isoformat() for i in range(1, 32))
JANUARY_FILL = frozenset(JANUARY[10:]) - MONTHLY
WINTER_WINDOWS = {"half": JANUARY[:15], "through23": JANUARY[:23], "january": JANUARY}
PILOTS = MONTHLY | REPLICATION | OPENING | JANUARY_FILL | {"2019-01-10", MINIMUM}


def planned(start):
    if start not in {day + "T00" for day in PILOTS}:
        raise ValueError("unexpected directional pilot date")


if __name__ == "__main__":
    planned(sys.argv[1])
