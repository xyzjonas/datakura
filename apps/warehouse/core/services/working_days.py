from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache

import holidays


@lru_cache(maxsize=1)
def _czech_holidays() -> holidays.HolidayBase:
    # years are loaded lazily on lookup
    return holidays.CZ()


def is_working_day(day: date) -> bool:
    """Monday-Friday that is not a Czech public holiday."""
    return day.weekday() < 5 and day not in _czech_holidays()


def subtract_working_days(day: date, days: int) -> date:
    """
    `day` minus `days` Czech working days (no weekends, no public holidays).

    0 days = `day` itself, rolled back to the previous working day when it is not one.
    """
    if days < 0:
        raise ValueError("days must not be negative")
    result = day
    while not is_working_day(result):
        result -= timedelta(days=1)
    remaining = days
    while remaining > 0:
        result -= timedelta(days=1)
        if is_working_day(result):
            remaining -= 1
    return result
