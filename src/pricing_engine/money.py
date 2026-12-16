"""Decimal-based money parsing and rounding utilities."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

from pricing_engine.exceptions import InvalidMoneyError

__all__ = [
    "PAISA",
    "to_decimal",
    "round_money",
    "money",
]

PAISA = Decimal("0.01")
_LOCAL_PRECISION = 50


def to_decimal(
    value: str | int | Decimal,
    *,
    allow_negative: bool = False,
) -> Decimal:
    """Convert a string, integer, or Decimal into a finite Decimal.

    Args:
        value: Input value as ``str``, ``int``, or ``Decimal``. Floats,
            booleans, ``None``, and other types are rejected.
        allow_negative: Whether negative values are permitted.

    Returns:
        A finite ``Decimal`` representation of ``value``.

    Raises:
        InvalidMoneyError: If ``value`` has an unsupported type, invalid
            string format (including commas or currency symbols), is
            non-finite, or is negative when ``allow_negative`` is False.
    """
    if isinstance(value, float):
        raise InvalidMoneyError(
            "Floats are not allowed for money; pass a string or Decimal."
        )
    if isinstance(value, bool) or value is None:
        raise InvalidMoneyError(
            f"Invalid money type {type(value).__name__!r}; "
            "floats are not allowed, pass a string, int, or Decimal."
        )

    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, int):
        result = Decimal(value)
    elif isinstance(value, str):
        result = _parse_decimal_string(value)
    else:
        raise InvalidMoneyError(
            f"Unsupported money type {type(value).__name__!r}; "
            "floats are not allowed, pass a string, int, or Decimal."
        )

    if not result.is_finite():
        raise InvalidMoneyError("Money value must be finite (not NaN or Infinity).")

    if not allow_negative and result < 0:
        raise InvalidMoneyError(f"Negative money value is not allowed: {result}.")

    return result


def _parse_decimal_string(raw: str) -> Decimal:
    """Parse a stripped numeric string into a Decimal, rejecting formatting."""
    stripped = raw.strip()
    if not stripped:
        raise InvalidMoneyError("Money string cannot be empty.")
    if "," in stripped or "_" in stripped:
        raise InvalidMoneyError(
            f"Formatted separators are not allowed in money string: {raw!r}."
        )
    if any(ch in stripped for ch in ("₹", "$", "€", "£")):
        raise InvalidMoneyError(
            f"Currency symbols are not allowed in money string: {raw!r}."
        )

    try:
        return Decimal(stripped)
    except InvalidOperation as exc:
        raise InvalidMoneyError(f"Invalid money string: {raw!r}.") from exc


def round_money(value: Decimal) -> Decimal:
    """Round a Decimal to 2 decimal places using ROUND_HALF_UP.

    Uses a local decimal context with high precision so large values do not
    trigger ``InvalidOperation`` and the global context remains untouched.

    Args:
        value: A finite ``Decimal`` value.

    Returns:
        The value quantized to ``PAISA`` (2 decimal places).

    Raises:
        InvalidMoneyError: If ``value`` is not a finite ``Decimal``.
    """
    if not isinstance(value, Decimal) or not value.is_finite():
        raise InvalidMoneyError("round_money requires a finite Decimal.")

    with localcontext() as ctx:
        ctx.prec = _LOCAL_PRECISION
        ctx.rounding = ROUND_HALF_UP
        quantized = value.quantize(PAISA)

    if quantized == 0:
        return Decimal("0.00")
    return quantized


def money(
    value: str | int | Decimal,
    *,
    allow_negative: bool = False,
) -> Decimal:
    """Parse and round a monetary value to the nearest paisa.

    Args:
        value: Input value as ``str``, ``int``, or ``Decimal``.
        allow_negative: Whether negative values are permitted.

    Returns:
        A ``Decimal`` rounded to 2 decimal places using ``ROUND_HALF_UP``.
    """
    return round_money(to_decimal(value, allow_negative=allow_negative))
