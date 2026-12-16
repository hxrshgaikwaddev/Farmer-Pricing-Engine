"""GST slab domain model."""

from dataclasses import dataclass
from decimal import Decimal

from pricing_engine.exceptions import ConfigValidationError
from pricing_engine.models._validators import (
    require_finite_decimal,
    require_non_empty_str,
)

__all__ = ["GSTSlab"]

_HUNDRED = Decimal("100")


@dataclass(frozen=True, slots=True)
class GSTSlab:
    """Represents a GST tax rate for a product category.

    Attributes:
        category: Non-empty product category key.
        rate_percent: GST percentage (>= 0 and <= 100).
    """

    category: str
    rate_percent: Decimal

    def __post_init__(self) -> None:
        require_non_empty_str(
            self.category, "GSTSlab", "category", ConfigValidationError
        )
        rate = require_finite_decimal(
            self.rate_percent, "GSTSlab", "rate_percent", ConfigValidationError
        )
        if rate < 0 or rate > _HUNDRED:
            raise ConfigValidationError(
                f"GSTSlab.rate_percent must be >= 0 and <= 100, got {self.rate_percent!r}."
            )
