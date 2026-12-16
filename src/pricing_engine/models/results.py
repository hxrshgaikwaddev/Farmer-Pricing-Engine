"""Pricing output result containers."""

from dataclasses import dataclass
from decimal import Decimal

__all__ = ["LineResult", "Invoice"]


@dataclass(frozen=True, slots=True)
class LineResult:
    """Calculated pricing breakdown for a single cart line.

    Attributes:
        product_id: Product identifier.
        product_name: Product display name.
        category: Product category key.
        quantity: Purchased quantity.
        unit_price: Unit price before discounts.
        gross_amount: ``unit_price * quantity``.
        applied_rule_ids: Ordered tuple of applied product discount rule IDs.
        discount_amount: Rounded product discount amount.
        discounted_amount: ``gross_amount - discount_amount``.
        coupon_amount: Rounded coupon discount allocated to this line.
        taxable_amount: ``discounted_amount - coupon_amount``.
        gst_rate_percent: GST rate percentage for the product category.
        gst_amount: Rounded GST amount for this line.
        line_total: ``taxable_amount + gst_amount``.
    """

    product_id: str
    product_name: str
    category: str
    quantity: int
    unit_price: Decimal
    gross_amount: Decimal
    applied_rule_ids: tuple[str, ...]
    discount_amount: Decimal
    discounted_amount: Decimal
    coupon_amount: Decimal
    taxable_amount: Decimal
    gst_rate_percent: Decimal
    gst_amount: Decimal
    line_total: Decimal


@dataclass(frozen=True, slots=True)
class Invoice:
    """Aggregated pricing breakdown for an entire cart.

    Attributes:
        lines: Tuple of per-line pricing results.
        gross_total: Sum of line ``gross_amount`` values.
        total_discount: Sum of line ``discount_amount`` values.
        subtotal_after_discount: Sum of line ``discounted_amount`` values.
        coupon_code: Applied coupon code, or ``None``.
        total_coupon_discount: Sum of line ``coupon_amount`` values.
        taxable_total: Sum of line ``taxable_amount`` values.
        total_gst: Sum of line ``gst_amount`` values.
        grand_total: Sum of line ``line_total`` values.
    """

    lines: tuple[LineResult, ...]
    gross_total: Decimal
    total_discount: Decimal
    subtotal_after_discount: Decimal
    coupon_code: str | None
    total_coupon_discount: Decimal
    taxable_total: Decimal
    total_gst: Decimal
    grand_total: Decimal
