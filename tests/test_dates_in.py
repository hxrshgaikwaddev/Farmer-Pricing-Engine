"""Unit tests for pricing_engine.dates_in."""

from datetime import date, datetime, timezone

import pytest

from pricing_engine.dates_in import (
    IST,
    format_date_in,
    is_expired,
    now_ist,
    parse_date_in,
)
from pricing_engine.exceptions import InvalidDateError


def test_format_date_in_date_and_aware_datetime() -> None:
    """format_date_in formats dates and converts aware datetimes to IST."""
    assert format_date_in(date(2026, 12, 16)) == "16/12/2026"

    ist_dt = datetime(2026, 12, 16, 10, 30, tzinfo=IST)
    assert format_date_in(ist_dt) == "16/12/2026"

    # 2026-12-15 20:00 UTC is 2026-12-16 01:30 IST
    utc_dt = datetime(2026, 12, 15, 20, 0, tzinfo=timezone.utc)
    assert format_date_in(utc_dt) == "16/12/2026"


def test_format_date_in_naive_datetime_raises() -> None:
    """format_date_in rejects naive datetimes."""
    with pytest.raises(InvalidDateError):
        format_date_in(datetime(2026, 12, 16, 10, 0))


def test_parse_date_in_valid() -> None:
    """parse_date_in parses strict DD/MM/YYYY strings."""
    assert parse_date_in("16/12/2026") == date(2026, 12, 16)
    assert parse_date_in("05/01/2026") == date(2026, 1, 5)


@pytest.mark.parametrize(
    "invalid_text",
    [
        "5/1/2026",
        "2026-12-15",
        "31/02/2026",
        "abc",
        "",
        "16/12/26",
    ],
)
def test_parse_date_in_invalid_raises(invalid_text: str) -> None:
    """parse_date_in rejects non-DD/MM/YYYY formats and impossible calendar dates."""
    with pytest.raises(InvalidDateError):
        parse_date_in(invalid_text)


def test_is_expired_inclusive_end_of_day_and_utc_boundary() -> None:
    """is_expired is inclusive through 23:59 IST and respects IST day boundaries."""
    expiry = date(2026, 12, 16)

    # 23:59 IST on expiry date -> NOT expired
    before_midnight_ist = datetime(2026, 12, 16, 23, 59, tzinfo=IST)
    assert is_expired(expiry, now=before_midnight_ist) is False

    # 00:00 IST next day -> expired
    midnight_next_day_ist = datetime(2026, 12, 17, 0, 0, tzinfo=IST)
    assert is_expired(expiry, now=midnight_next_day_ist) is True

    # 2026-12-16 19:00 UTC == 2026-12-17 00:30 IST -> expired in IST
    utc_previous_day_ist_next_day = datetime(2026, 12, 16, 19, 0, tzinfo=timezone.utc)
    assert is_expired(expiry, now=utc_previous_day_ist_next_day) is True


def test_is_expired_naive_now_raises() -> None:
    """is_expired rejects a naive datetime for now."""
    with pytest.raises(InvalidDateError):
        is_expired(date(2026, 12, 16), now=datetime(2026, 12, 16, 12, 0))


def test_now_ist_returns_aware_asia_kolkata_datetime() -> None:
    """now_ist returns a timezone-aware datetime in Asia/Kolkata."""
    current = now_ist()
    assert current.tzinfo is not None
    assert current.tzinfo == IST
    assert str(current.tzinfo) == "Asia/Kolkata"
