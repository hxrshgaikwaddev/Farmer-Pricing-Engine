"""Unit tests for pricing_engine.money."""

from decimal import Decimal

import pytest

from pricing_engine.exceptions import InvalidMoneyError
from pricing_engine.money import PAISA, money, round_money, to_decimal


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("100", Decimal("100")),
        ("  42.50  ", Decimal("42.50")),
        (250, Decimal("250")),
        (0, Decimal("0")),
        (Decimal("99.995"), Decimal("99.995")),
    ],
)
def test_to_decimal_accepts_valid_types_and_strips_whitespace(
    raw: str | int | Decimal,
    expected: Decimal,
) -> None:
    """to_decimal accepts str, int, and Decimal and strips whitespace."""
    assert to_decimal(raw) == expected


@pytest.mark.parametrize(
    "invalid_value",
    [
        10.5,
        0.0,
        True,
        False,
        None,
        "",
        "   ",
        "abc",
        "1,000",
        "₹100",
        "NaN",
        "Infinity",
        "-Infinity",
        Decimal("NaN"),
        Decimal("Infinity"),
    ],
)
def test_to_decimal_rejects_invalid_inputs(invalid_value: object) -> None:
    """to_decimal rejects floats, bools, None, formatted strings, and non-finites."""
    with pytest.raises(InvalidMoneyError):
        to_decimal(invalid_value)  # type: ignore[arg-type]


def test_to_decimal_float_error_message_mentions_floats() -> None:
    """to_decimal error message for float states floats are not allowed."""
    with pytest.raises(InvalidMoneyError, match="Floats are not allowed"):
        to_decimal(12.34)  # type: ignore[arg-type]


def test_to_decimal_negative_handling() -> None:
    """to_decimal rejects negatives by default and allows them when opted in."""
    with pytest.raises(InvalidMoneyError):
        to_decimal("-10.00")

    assert to_decimal("-10.00", allow_negative=True) == Decimal("-10.00")
    assert to_decimal(-5, allow_negative=True) == Decimal("-5")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (Decimal("10.125"), Decimal("10.13")),
        (Decimal("10.124"), Decimal("10.12")),
        (Decimal("0.005"), Decimal("0.01")),
        (Decimal("0.004"), Decimal("0.00")),
        (Decimal("2.675"), Decimal("2.68")),
        (Decimal("1.5"), Decimal("1.50")),
        (Decimal("-0.001"), Decimal("0.00")),
    ],
)
def test_round_money_half_up(raw: Decimal, expected: Decimal) -> None:
    """round_money uses ROUND_HALF_UP to nearest paisa."""
    result = round_money(raw)
    assert result == expected
    assert result.as_tuple().exponent == -2


def test_round_money_very_large_value_does_not_raise() -> None:
    """round_money handles very large Decimals without InvalidOperation."""
    large = Decimal("9999999999999999999999999.995")
    assert round_money(large) == Decimal("10000000000000000000000000.00")


def test_money_end_to_end_and_exact_decimal_arithmetic() -> None:
    """money() parses and rounds end-to-end with exact Decimal arithmetic."""
    assert PAISA == Decimal("0.01")
    assert money("10.125") == Decimal("10.13")
    assert money("-10.125", allow_negative=True) == Decimal("-10.13")
    assert money(Decimal("0.1") + Decimal("0.2")) == Decimal("0.30")
    assert Decimal("0.1") + Decimal("0.2") == Decimal("0.3")
