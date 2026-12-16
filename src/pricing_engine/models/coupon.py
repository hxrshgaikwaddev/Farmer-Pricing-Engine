"""Coupon domain model."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from pricing_engine.exceptions import ConfigValidationError
from pricing_engine.models._validators import (
    require_finite_decimal,
    require_non_empty_str,
)

__all__ = ["Coupon"]

_HUNDRED = Decimal("100")


@dataclass(frozen=True, slots=True)
class Coupon:
    """Represents a cart-level promotional coupon.

    Attributes:
        code: Non-empty unique coupon code.
        percent: Discount percentage (> 0 and <= 100).
        expiry_date: Inclusive last valid calendar date in IST.
        min_order_value: Minimum post-product-discount subtotal required (>= 0).
    """

    code: str
    percent: Decimal
    expiry_date: date
    min_order_value: Decimal

    def __post_init__(self) -> None:
        require_non_empty_str(self.code, "Coupon", "code", ConfigValidationError)
        pct = require_finite_decimal(
            self.percent, "Coupon", "percent", ConfigValidationError
        )
        if pct <= 0 or pct > _HUNDRED:
            raise ConfigValidationError(
                f"Coupon.percent must be > 0 and <= 100, got {self.percent!r}."
            )
        if isinstance(self.expiry_date, datetime) or not isinstance(
            self.expiry_date, date
        ):
            raise ConfigValidationError(
                f"Coupon.expiry_date must be a date (not datetime), got {self.expiry_date!r}."
            )
        min_val = require_finite_decimal(
            self.min_order_value, "Coupon", "min_order_value", ConfigValidationError
        )
        if min_val < 0:
            raise ConfigValidationError(
                f"Coupon.min_order_value must be >= 0, got {self.min_order_value!r}."
            )
