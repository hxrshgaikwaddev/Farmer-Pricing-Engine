"""Top-level pricing configuration container."""

from dataclasses import dataclass

from pricing_engine.models.coupon import Coupon
from pricing_engine.models.discount import DiscountRule
from pricing_engine.models.gst import GSTSlab
from pricing_engine.models.product import Product

__all__ = ["PricingConfig"]


@dataclass(frozen=True, slots=True)
class PricingConfig:
    """Complete validated pricing configuration loaded from JSON.

    Attributes:
        products: Mapping of product ID to :class:`Product`.
        gst_slabs: Mapping of category key to :class:`GSTSlab`.
        discount_rules: Tuple of configured :class:`DiscountRule` objects.
        coupons: Mapping of uppercase coupon code to :class:`Coupon`.
    """

    products: dict[str, Product]
    gst_slabs: dict[str, GSTSlab]
    discount_rules: tuple[DiscountRule, ...]
    coupons: dict[str, Coupon]
