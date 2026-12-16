"""Shared field validation helpers for domain and configuration models."""

from decimal import Decimal

from pricing_engine.exceptions import PricingEngineError


def require_non_empty_str(
    value: object,
    model: str,
    field: str,
    exc_type: type[PricingEngineError],
) -> None:
    """Validate that ``value`` is a non-empty string after stripping."""
    if not isinstance(value, str) or not value.strip():
        raise exc_type(
            f"{model}.{field} must be a non-empty string, got {value!r}."
        )


def require_finite_decimal(
    value: object,
    model: str,
    field: str,
    exc_type: type[PricingEngineError],
) -> Decimal:
    """Validate that ``value`` is a finite ``Decimal``."""
    if not isinstance(value, Decimal) or not value.is_finite():
        raise exc_type(
            f"{model}.{field} must be a finite Decimal, got {value!r}."
        )
    return value


def require_int_not_bool(
    value: object,
    model: str,
    field: str,
    exc_type: type[PricingEngineError],
) -> int:
    """Validate that ``value`` is an ``int`` and not a ``bool``."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise exc_type(
            f"{model}.{field} must be an int (not bool), got {value!r}."
        )
    return value
