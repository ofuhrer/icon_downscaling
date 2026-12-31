"""Predeclare two 2019 dates in each middle month of a calendar quarter."""

import calendar
from datetime import date
import sys

import numpy as np


def draws():
    """Sampling without replacement, independent of station and model outcomes."""
    rng = np.random.default_rng(2019)
    pairs = []
    for month in (2, 5, 8, 11):
        days = rng.choice(calendar.monthrange(2019, month)[1], size=2, replace=False) + 1
        pairs.append([date(2019, month, int(day)).isoformat() for day in days])
    return tuple(zip(*pairs, strict=True))


WAVES = draws()
PILOTS = frozenset(("2019-01-10", *WAVES[0], *WAVES[1]))


def planned(start):
    if start not in {day + "T00" for day in PILOTS}:
        raise ValueError("unexpected directional pilot date")


if __name__ == "__main__":
    planned(sys.argv[1])
