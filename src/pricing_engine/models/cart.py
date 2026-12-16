"""Cart line domain model."""

from dataclasses import dataclass

from pricing_engine.exceptions import InvalidCartError
from pricing_engine.models._validators import (
    require_int_not_bool,
    require_non_empty_str,
)

__all__ = ["CartLine"]


@dataclass(frozen=True, slots=True)
class CartLine:
    """Represents a single product line item in a shopping cart.

    Attributes:
        product_id: Non-empty identifier of the product being purchased.
        quantity: Positive integer quantity (> 0).
    """

    product_id: str
    quantity: int

    def __post_init__(self) -> None:
        require_non_empty_str(
            self.product_id, "CartLine", "product_id", InvalidCartError
        )
        qty = require_int_not_bool(
            self.quantity, "CartLine", "quantity", InvalidCartError
        )
        if qty <= 0:
            raise InvalidCartError(
                f"CartLine.quantity must be > 0, got {self.quantity!r}."
            )
