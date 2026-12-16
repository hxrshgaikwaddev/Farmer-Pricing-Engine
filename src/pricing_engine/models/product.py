"""Product domain model."""

from dataclasses import dataclass
from decimal import Decimal

from pricing_engine.exceptions import ConfigValidationError
from pricing_engine.models._validators import (
    require_finite_decimal,
    require_non_empty_str,
)

__all__ = ["Product"]


@dataclass(frozen=True, slots=True)
class Product:
    """Represents a catalog product priced by the engine.

    Attributes:
        id: Unique non-empty product identifier.
        name: Non-empty display name.
        category: Non-empty product category key mapped to a GST slab.
        unit_price: Non-negative unit price as a ``Decimal``.
    """

    id: str
    name: str
    category: str
    unit_price: Decimal

    def __post_init__(self) -> None:
        require_non_empty_str(self.id, "Product", "id", ConfigValidationError)
        require_non_empty_str(self.name, "Product", "name", ConfigValidationError)
        require_non_empty_str(
            self.category, "Product", "category", ConfigValidationError
        )
        price = require_finite_decimal(
            self.unit_price, "Product", "unit_price", ConfigValidationError
        )
        if price < 0:
            raise ConfigValidationError(
                f"Product.unit_price must be >= 0, got {self.unit_price!r}."
            )
