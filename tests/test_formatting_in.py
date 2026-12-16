"""Unit tests for pricing_engine.formatting_in."""

from decimal import Decimal

import pytest

from pricing_engine.exceptions import InvalidMoneyError
from pricing_engine.formatting_in import (
    format_inr,
    format_inr_short,
    format_number_in,
    group_indian,
)


@pytest.mark.parametrize(
    ("digits", "expected"),
    [
        ("0", "0"),
        ("999", "999"),
        ("1000", "1,000"),
        ("100000", "1,00,000"),
        ("1234567", "12,34,567"),
        ("123456789", "12,34,56,789"),
    ],
)
def test_group_indian(digits: str, expected: str) -> None:
    """group_indian applies Indian 3-then-2 digit grouping."""
    assert group_indian(digits) == expected


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        (0, "₹0.00"),
        (5, "₹5.00"),
        ("999.5", "₹999.50"),
        (1000, "₹1,000.00"),
        (100000, "₹1,00,000.00"),
        ("1234567.89", "₹12,34,567.89"),
        (12500000, "₹1,25,00,000.00"),
        ("5000000000.00", "₹5,00,00,00,000.00"),
    ],
)
def test_format_inr_positive_values(
    amount: str | int | Decimal,
    expected: str,
) -> None:
    """format_inr formats positive amounts with Indian grouping and two decimals."""
    assert format_inr(amount) == expected


def test_format_inr_negative_and_without_symbol() -> None:
    """format_inr places minus before symbol and supports symbol=False."""
    assert format_inr("-1234.50") == "-₹1,234.50"
    assert format_inr("1234567.89", symbol=False) == "12,34,567.89"
    assert format_inr("-1234.50", symbol=False) == "-1,234.50"


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        ("99999.994", "₹99,999.99"),
        ("100000", "₹1.00 lakh"),
        ("1234567.891", "₹12.35 lakh"),
        ("10000000", "₹1.00 crore"),
        ("12500000", "₹1.25 crore"),
        ("9999999.99", "₹1.00 crore"),
        ("99999.995", "₹1.00 lakh"),
    ],
)
def test_format_inr_short_units_and_rollover(
    amount: str,
    expected: str,
) -> None:
    """format_inr_short selects units post-rounding and handles lakh/crore rollover."""
    assert format_inr_short(amount) == expected


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        ("-50000", "-₹50,000.00"),
        ("-1234567.891", "-₹12.35 lakh"),
        ("-9999999.99", "-₹1.00 crore"),
    ],
)
def test_format_inr_short_negative_values(amount: str, expected: str) -> None:
    """format_inr_short keeps the negative sign before the Rupee symbol."""
    assert format_inr_short(amount) == expected


def test_format_number_in_and_float_rejection() -> None:
    """format_number_in formats ints/strings with optional decimals and rejects floats."""
    assert format_number_in(1250000) == "12,50,000"
    assert format_number_in("1234567.895", decimals=2) == "12,34,567.90"
    assert format_number_in("-100000") == "-1,00,000"

    with pytest.raises(InvalidMoneyError):
        format_number_in(1234.5)  # type: ignore[arg-type]
