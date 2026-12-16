"""Indian locale number and currency formatting utilities."""

from decimal import Decimal, ROUND_HALF_UP, localcontext

from pricing_engine.exceptions import InvalidMoneyError
from pricing_engine.money import money, round_money, to_decimal

__all__ = [
    "group_indian",
    "format_inr",
    "format_inr_short",
    "format_number_in",
]

_LAKH = Decimal("100000")
_CRORE = Decimal("10000000")
_ROLLOVER_THRESHOLD = Decimal("100.00")
_LOCAL_PRECISION = 50


def group_indian(integer_digits: str) -> str:
    """Group an unsigned digit string using the Indian numbering system.

    Places the last three digits together and groups preceding digits in
    pairs (for example, ``"1234567"`` becomes ``"12,34,567"``).

    Args:
        integer_digits: Non-empty string of ASCII digits.

    Returns:
        The digit string with Indian comma grouping applied.

    Raises:
        InvalidMoneyError: If ``integer_digits`` is empty or not all digits.
    """
    if not integer_digits or not integer_digits.isdigit():
        raise InvalidMoneyError(
            f"group_indian requires a non-empty digit string, got {integer_digits!r}."
        )
    if len(integer_digits) <= 3:
        return integer_digits

    head = integer_digits[:-3]
    tail = integer_digits[-3:]
    pairs: list[str] = []
    while len(head) > 2:
        pairs.append(head[-2:])
        head = head[:-2]
    if head:
        pairs.append(head)
    pairs.reverse()
    return f"{','.join(pairs)},{tail}"


def _format_grouped_decimal(abs_value: Decimal, decimals: int) -> str:
    """Format a non-negative, already-quantized Decimal with Indian grouping."""
    formatted = f"{abs_value:.{decimals}f}"
    if decimals == 0:
        return group_indian(formatted)
    int_part, dec_part = formatted.split(".")
    return f"{group_indian(int_part)}.{dec_part}"


def format_inr(amount: str | int | Decimal, *, symbol: bool = True) -> str:
    """Format an amount in Indian Rupees with full Indian digit grouping.

    Args:
        amount: Monetary value accepted by :func:`money` (negatives allowed).
        symbol: Whether to include the ``₹`` currency symbol.

    Returns:
        Formatted currency string with two decimal places, such as
        ``"₹12,34,567.89"`` or ``"-₹1,234.50"``.
    """
    rounded = money(amount, allow_negative=True)
    sign = "-" if rounded < 0 else ""
    prefix = "₹" if symbol else ""
    grouped = _format_grouped_decimal(abs(rounded), 2)
    return f"{sign}{prefix}{grouped}"


def format_inr_short(amount: str | int | Decimal) -> str:
    """Format an amount in INR using lakh/crore short form when >= 1 lakh.

    The unit (rupees, lakh, or crore) is determined after rounding to the
    nearest paisa, and lakh-to-crore rollover is handled after rounding to
    two decimal places.

    Args:
        amount: Monetary value accepted by :func:`money` (negatives allowed).

    Returns:
        Compact formatted currency string, such as ``"₹12.35 lakh"`` or
        ``"₹1.00 crore"``.
    """
    rounded = money(amount, allow_negative=True)
    abs_val = abs(rounded)
    if abs_val < _LAKH:
        return format_inr(rounded)

    sign = "-" if rounded < 0 else ""
    if abs_val < _CRORE:
        lakhs = round_money(abs_val / _LAKH)
        if lakhs < _ROLLOVER_THRESHOLD:
            return f"{sign}₹{_format_grouped_decimal(lakhs, 2)} lakh"

    crores = round_money(abs_val / _CRORE)
    return f"{sign}₹{_format_grouped_decimal(crores, 2)} crore"


def format_number_in(value: str | int | Decimal, *, decimals: int = 0) -> str:
    """Format a non-monetary number with Indian digit grouping.

    Args:
        value: Numeric value as ``str``, ``int``, or ``Decimal`` (no floats).
        decimals: Number of decimal places to round to using ``ROUND_HALF_UP``.

    Returns:
        Indian-grouped number string (for example, ``"12,50,000"``).

    Raises:
        InvalidMoneyError: If ``value`` is invalid or ``decimals`` is negative.
    """
    if isinstance(decimals, bool) or not isinstance(decimals, int) or decimals < 0:
        raise InvalidMoneyError(
            f"decimals must be a non-negative integer, got {decimals!r}."
        )

    dec_value = to_decimal(value, allow_negative=True)
    quantum = Decimal(1) if decimals == 0 else Decimal(10) ** -decimals

    with localcontext() as ctx:
        ctx.prec = _LOCAL_PRECISION
        ctx.rounding = ROUND_HALF_UP
        quantized = dec_value.quantize(quantum)

    if quantized == 0:
        quantized = Decimal(0).quantize(quantum)

    sign = "-" if quantized < 0 else ""
    return f"{sign}{_format_grouped_decimal(abs(quantized), decimals)}"
