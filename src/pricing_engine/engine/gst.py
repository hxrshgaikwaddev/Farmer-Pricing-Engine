"""GST slab lookup and per-line tax calculation."""

from collections.abc import Mapping
from decimal import Decimal, localcontext

from pricing_engine.exceptions import ConfigValidationError
from pricing_engine.models import GSTSlab
from pricing_engine.money import round_money, to_decimal

__all__ = [
    "gst_rate_for",
    "calculate_gst",
]

_HUNDRED = Decimal("100")
_LOCAL_PRECISION = 50


def gst_rate_for(category: str, gst_slabs: Mapping[str, GSTSlab]) -> Decimal:
    """Return the configured GST rate percentage for a product category.

    Args:
        category: Product category key.
        gst_slabs: Mapping of category keys to :class:`GSTSlab` objects.

    Returns:
        GST rate percentage as a ``Decimal``.

    Raises:
        ConfigValidationError: If ``category`` has no configured GST slab.
    """
    slab = gst_slabs.get(category)
    if slab is None:
        raise ConfigValidationError(
            f"No GST slab configured for category {category!r}."
        )
    return slab.rate_percent


def calculate_gst(taxable_amount: Decimal, rate_percent: Decimal) -> Decimal:
    """Compute rounded GST for a line's taxable amount.

    Args:
        taxable_amount: Line amount after product and coupon discounts.
        rate_percent: GST rate percentage.

    Returns:
        GST amount rounded half-up to the nearest paisa.
    """
    taxable = to_decimal(taxable_amount)
    rate = to_decimal(rate_percent)
    with localcontext() as ctx:
        ctx.prec = _LOCAL_PRECISION
        raw = taxable * rate / _HUNDRED
    return round_money(raw)
