"""Coupon lookup, validation, and per-line discount calculation."""

from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal, localcontext

from pricing_engine.dates_in import format_date_in, is_expired
from pricing_engine.exceptions import (
    CouponExpiredError,
    CouponMinimumNotMetError,
    CouponNotFoundError,
)
from pricing_engine.formatting_in import format_inr
from pricing_engine.models import Coupon
from pricing_engine.money import round_money, to_decimal

__all__ = [
    "find_coupon",
    "validate_coupon",
    "coupon_discount_amount",
]

_HUNDRED = Decimal("100")
_LOCAL_PRECISION = 50


def find_coupon(code: str, coupons: Mapping[str, Coupon]) -> Coupon:
    """Look up a coupon by code (case-insensitive, surrounding whitespace ignored).

    Args:
        code: Coupon code provided by the caller.
        coupons: Mapping of uppercase coupon codes to :class:`Coupon` objects.

    Returns:
        The matching :class:`Coupon`.

    Raises:
        CouponNotFoundError: If ``code`` is blank or does not exist in ``coupons``.
    """
    if not isinstance(code, str):
        raise CouponNotFoundError(f"Coupon {code!r} was not found.")
    normalized = code.strip().upper()
    if not normalized or normalized not in coupons:
        raise CouponNotFoundError(f"Coupon {code!r} was not found.")
    return coupons[normalized]


def validate_coupon(
    coupon: Coupon,
    subtotal_after_discount: Decimal,
    *,
    now: datetime | None = None,
) -> None:
    """Validate coupon expiry (in IST) and minimum order requirement.

    Args:
        coupon: Coupon to validate.
        subtotal_after_discount: Cart subtotal after product discounts.
        now: Optional timezone-aware ``datetime`` for deterministic testing.

    Raises:
        CouponExpiredError: If the current IST date is strictly after
            ``coupon.expiry_date``.
        CouponMinimumNotMetError: If ``subtotal_after_discount`` is strictly
            less than ``coupon.min_order_value``.
    """
    if is_expired(coupon.expiry_date, now=now):
        raise CouponExpiredError(
            f"Coupon {coupon.code!r} expired on {format_date_in(coupon.expiry_date)}."
        )

    subtotal = to_decimal(subtotal_after_discount)
    if subtotal < coupon.min_order_value:
        raise CouponMinimumNotMetError(
            f"Coupon {coupon.code!r} needs a minimum order of "
            f"{format_inr(coupon.min_order_value)} after discounts; "
            f"current subtotal is {format_inr(subtotal)}."
        )


def coupon_discount_amount(discounted_amount: Decimal, coupon: Coupon) -> Decimal:
    """Compute the rounded coupon discount for a single line's discounted amount.

    Args:
        discounted_amount: Line amount after product discounts.
        coupon: Validated :class:`Coupon`.

    Returns:
        Coupon discount amount rounded half-up to the nearest paisa.
    """
    amount = to_decimal(discounted_amount)
    with localcontext() as ctx:
        ctx.prec = _LOCAL_PRECISION
        raw = amount * coupon.percent / _HUNDRED
    return round_money(raw)
