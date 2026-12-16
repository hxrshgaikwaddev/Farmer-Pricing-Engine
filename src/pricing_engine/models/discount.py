"""Discount rule domain model."""

from dataclasses import dataclass
from decimal import Decimal

from pricing_engine.exceptions import ConfigValidationError
from pricing_engine.models._validators import (
    require_finite_decimal,
    require_int_not_bool,
    require_non_empty_str,
)
from pricing_engine.models.product import Product

__all__ = ["DiscountRule"]

_HUNDRED = Decimal("100")


@dataclass(frozen=True, slots=True)
class DiscountRule:
    """Represents a percentage-based product discount rule.

    Attributes:
        id: Unique non-empty rule identifier.
        name: Non-empty human-readable rule name.
        percent: Discount percentage (> 0 and <= 100).
        categories: Product categories this rule applies to.
        product_ids: Specific product IDs this rule applies to.
        priority: Non-negative integer priority; lower numbers apply first.
        exclusive: If True, no other product discount applies to a matched line.
    """

    id: str
    name: str
    percent: Decimal
    categories: tuple[str, ...]
    product_ids: tuple[str, ...]
    priority: int
    exclusive: bool = False

    def __post_init__(self) -> None:
        require_non_empty_str(self.id, "DiscountRule", "id", ConfigValidationError)
        require_non_empty_str(self.name, "DiscountRule", "name", ConfigValidationError)
        pct = require_finite_decimal(
            self.percent, "DiscountRule", "percent", ConfigValidationError
        )
        if pct <= 0 or pct > _HUNDRED:
            raise ConfigValidationError(
                f"DiscountRule.percent must be > 0 and <= 100, got {self.percent!r}."
            )
        prio = require_int_not_bool(
            self.priority, "DiscountRule", "priority", ConfigValidationError
        )
        if prio < 0:
            raise ConfigValidationError(
                f"DiscountRule.priority must be >= 0, got {self.priority!r}."
            )
        if not isinstance(self.exclusive, bool):
            raise ConfigValidationError(
                f"DiscountRule.exclusive must be a bool, got {self.exclusive!r}."
            )
        if not self.categories and not self.product_ids:
            raise ConfigValidationError(
                "DiscountRule must target at least one category or product_id; "
                f"got categories={self.categories!r}, product_ids={self.product_ids!r}."
            )

    def matches(self, product: Product) -> bool:
        """Return True if this rule applies to the given product.

        Args:
            product: The catalog product to check against.

        Returns:
            ``True`` if ``product.category`` is in ``categories`` or
            ``product.id`` is in ``product_ids``.
        """
        return product.category in self.categories or product.id in self.product_ids
