"""Unit tests for pricing_engine.engine.coupons."""

from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from pricing_engine.config import load_config
from pricing_engine.dates_in import IST
from pricing_engine.engine.coupons import (
    coupon_discount_amount,
    find_coupon,
    validate_coupon,
)
from pricing_engine.exceptions import (
    CouponExpiredError,
    CouponMinimumNotMetError,
    CouponNotFoundError,
    InvalidDateError,
)
from pricing_engine.models import Coupon


def _make_coupon(
    code: str = "RABI2026",
    percent: str = "10",
    expiry: date = date(2026, 12, 31),
    min_order: str = "10000.00",
) -> Coupon:
    """Create a sample Coupon for tests."""
    return Coupon(
        code=code,
        percent=Decimal(percent),
        expiry_date=expiry,
        min_order_value=Decimal(min_order),
    )


def test_find_coupon_strips_and_uppercases() -> None:
    """find_coupon matches lowercase codes with surrounding spaces."""
    coupon = _make_coupon(code="RABI2026")
    coupons = {"RABI2026": coupon}

    found = find_coupon("  rabi2026  ", coupons)
    assert found is coupon


@pytest.mark.parametrize("bad_code", ["", "   ", "UNKNOWN"])
def test_find_coupon_blank_or_unknown_raises(bad_code: str) -> None:
    """find_coupon raises CouponNotFoundError for blank or unknown codes."""
    coupons = {"RABI2026": _make_coupon()}

    with pytest.raises(CouponNotFoundError):
        find_coupon(bad_code, coupons)


def test_validate_coupon_passes_when_valid() -> None:
    """validate_coupon succeeds when not expired and subtotal meets minimum."""
    coupon = _make_coupon(expiry=date(2026, 12, 31), min_order="10000.00")
    now = datetime(2026, 12, 17, 12, 0, tzinfo=IST)

    validate_coupon(coupon, Decimal("12000.00"), now=now)


def test_validate_coupon_expiring_today_ist_boundaries() -> None:
    """Coupon expiring today is valid at 23:59 IST and expired at 00:00 IST next day."""
    coupon = _make_coupon(expiry=date(2026, 12, 17), min_order="0")

    before_midnight = datetime(2026, 12, 17, 23, 59, tzinfo=IST)
    validate_coupon(coupon, Decimal("100.00"), now=before_midnight)

    next_day_midnight = datetime(2026, 12, 18, 0, 0, tzinfo=IST)
    with pytest.raises(CouponExpiredError):
        validate_coupon(coupon, Decimal("100.00"), now=next_day_midnight)


def test_validate_coupon_ist_vs_utc_day_boundary() -> None:
    """UTC still on expiry day but IST already past midnight counts as expired."""
    coupon = _make_coupon(expiry=date(2026, 12, 17), min_order="0")
    # 2026-12-17 19:00 UTC == 2026-12-18 00:30 IST
    utc_dt = datetime(2026, 12, 17, 19, 0, tzinfo=timezone.utc)

    with pytest.raises(CouponExpiredError):
        validate_coupon(coupon, Decimal("100.00"), now=utc_dt)


def test_sample_old2025_coupon_expired_message_has_formatted_date() -> None:
    """OLD2025 from sample_config raises CouponExpiredError with 31/12/2025."""
    cfg = load_config(Path("data/sample_config.json"))
    old_coupon = find_coupon("OLD2025", cfg.coupons)
    now = datetime(2026, 12, 17, 10, 0, tzinfo=IST)

    with pytest.raises(CouponExpiredError, match=r"31/12/2025"):
        validate_coupon(old_coupon, Decimal("5000.00"), now=now)


def test_validate_coupon_minimum_order_boundary() -> None:
    """Exactly at minimum passes; one paisa below raises with rupee amount."""
    coupon = _make_coupon(expiry=date(2026, 12, 31), min_order="10000.00")
    now = datetime(2026, 12, 17, 10, 0, tzinfo=IST)

    validate_coupon(coupon, Decimal("10000.00"), now=now)

    with pytest.raises(CouponMinimumNotMetError, match="₹10,000.00"):
        validate_coupon(coupon, Decimal("9999.99"), now=now)


def test_validate_coupon_checks_expiry_before_minimum() -> None:
    """When both expired and below minimum, CouponExpiredError is raised first."""
    coupon = _make_coupon(expiry=date(2025, 12, 31), min_order="10000.00")
    now = datetime(2026, 12, 17, 10, 0, tzinfo=IST)

    with pytest.raises(CouponExpiredError):
        validate_coupon(coupon, Decimal("100.00"), now=now)


@pytest.mark.parametrize(
    ("amount", "percent", "expected"),
    [
        ("10.10", "5", "0.51"),
        ("250.00", "100", "250.00"),
        ("0.00", "10", "0.00"),
    ],
)
def test_coupon_discount_amount_rounding_and_edges(
    amount: str,
    percent: str,
    expected: str,
) -> None:
    """coupon_discount_amount rounds half-up and handles 100% and 0.00."""
    coupon = _make_coupon(percent=percent)
    result = coupon_discount_amount(Decimal(amount), coupon)
    assert result == Decimal(expected)


def test_validate_coupon_naive_now_raises_invalid_date_error() -> None:
    """validate_coupon raises InvalidDateError when now is naive."""
    coupon = _make_coupon()
    naive_now = datetime(2026, 12, 17, 10, 0)

    with pytest.raises(InvalidDateError):
        validate_coupon(coupon, Decimal("15000.00"), now=naive_now)
