from datetime import date

import pytest

from apps.warehouse.core.services.working_days import (
    is_working_day,
    subtract_working_days,
)


@pytest.mark.parametrize(
    ("day", "days", "expected"),
    [
        # plain weekdays
        (date(2026, 3, 11), 0, date(2026, 3, 11)),
        (date(2026, 3, 11), 1, date(2026, 3, 10)),
        (date(2026, 3, 11), 5, date(2026, 3, 4)),
        # Monday - 1 working day = previous Friday
        (date(2026, 3, 9), 1, date(2026, 3, 6)),
        # weekend start: 0 days rolls back to Friday
        (date(2026, 3, 14), 0, date(2026, 3, 13)),
        (date(2026, 3, 15), 0, date(2026, 3, 13)),
        (date(2026, 3, 15), 1, date(2026, 3, 12)),
        # Easter 2026: Good Friday 3.4., Easter Monday 6.4.
        (date(2026, 4, 7), 1, date(2026, 4, 2)),
        (date(2026, 4, 6), 0, date(2026, 4, 2)),
        # the card example: Monday, Thu 24. + Fri 25.12. holidays, 1 day -> Wednesday
        (date(2026, 12, 28), 1, date(2026, 12, 23)),
        # year boundary: 1.1. is a holiday
        (date(2026, 1, 2), 1, date(2025, 12, 31)),
        (date(2026, 1, 1), 0, date(2025, 12, 31)),
        # long gap
        (date(2026, 3, 11), 20, date(2026, 2, 11)),
    ],
)
def test_subtract_working_days(day: date, days: int, expected: date) -> None:
    assert subtract_working_days(day, days) == expected


def test_holidays_before_monday_are_skipped() -> None:
    # 2026-07-06 (Mon) is Jan Hus day, 2026-07-05 (Sun) Cyril & Methodius:
    # Tue 7.7. - 1 working day skips the Monday holiday and the weekend
    assert subtract_working_days(date(2026, 7, 7), 1) == date(2026, 7, 3)


def test_negative_days_rejected() -> None:
    with pytest.raises(ValueError):
        subtract_working_days(date(2026, 3, 11), -1)


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2026, 3, 11), True),
        (date(2026, 3, 14), False),
        (date(2026, 5, 8), False),  # Victory day
        (date(2026, 12, 24), False),
    ],
)
def test_is_working_day(day: date, expected: bool) -> None:
    assert is_working_day(day) is expected
