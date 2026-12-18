"""End-to-end cart pricing pipeline."""

from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal

from pricing_engine.engine.coupons import (
    coupon_discount_amount,
    find_coupon,
    validate_coupon,
)
from pricing_engine.engine.discounts import DiscountOutcome, discount_line
from pricing_engine.engine.gst import calculate_gst, gst_rate_for
from pricing_engine.exceptions import InvalidCartError, UnknownProductError
from pricing_engine.models import (
    CartLine,
    Invoice,
    LineResult,
    PricingConfig,
    Product,
)
from pricing_engine.money import round_money

__all__ = ["merge_cart_lines", "price_cart"]

_ZERO = Decimal("0.00")


def merge_cart_lines(lines: Sequence[CartLine]) -> tuple[CartLine, ...]:
    """Merge duplicate cart lines by stripped ``product_id``, preserving order.

    Args:
        lines: Non-empty sequence of :class:`CartLine` items.

    Returns:
        Tuple of merged :class:`CartLine` items in order of first appearance.

    Raises:
        InvalidCartError: If ``lines`` is empty.
    """
    if not lines:
        raise InvalidCartError("Cart is empty; at least one cart line is required.")

    quantities_by_id: dict[str, int] = {}
    for line in lines:
        pid = line.product_id.strip()
        quantities_by_id[pid] = quantities_by_id.get(pid, 0) + line.quantity

    return tuple(
        CartLine(product_id=pid, quantity=qty) for pid, qty in quantities_by_id.items()
    )


def price_cart(
    lines: Sequence[CartLine],
    config: PricingConfig,
    *,
    coupon_code: str | None = None,
    now: datetime | None = None,
) -> Invoice:
    """Price a shopping cart end-to-end: product discounts, coupon, then GST.

    Args:
        lines: Non-empty sequence of :class:`CartLine` items.
        config: Validated :class:`PricingConfig`.
        coupon_code: Optional coupon code. ``None`` means no coupon; a blank
            string raises :class:`CouponNotFoundError`.
        now: Optional timezone-aware ``datetime`` for deterministic expiry checks.

    Returns:
        A complete :class:`Invoice` with rounded per-line results and summed
        totals.

    Raises:
        InvalidCartError: If the cart is empty.
        UnknownProductError: If a cart line references an unknown product ID.
        CouponError: If the coupon is not found, expired, or below minimum order.
    """
    merged_lines = merge_cart_lines(lines)

    resolved: list[tuple[CartLine, Product, DiscountOutcome]] = []
    for line in merged_lines:
        product = config.products.get(line.product_id)
        if product is None:
            raise UnknownProductError(
                f"Unknown product id: {line.product_id!r}."
            )
        outcome = discount_line(product, line.quantity, config.discount_rules)
        resolved.append((line, product, outcome))

    subtotal_after_discount = sum(
        (outcome.discounted_amount for _, _, outcome in resolved),
        _ZERO,
    )

    coupon = None
    applied_coupon_code: str | None = None
    if coupon_code is not None:
        coupon = find_coupon(coupon_code, config.coupons)
        validate_coupon(coupon, subtotal_after_discount, now=now)
        applied_coupon_code = coupon.code

    line_results: list[LineResult] = []
    for line, product, outcome in resolved:
        coupon_amt = (
            coupon_discount_amount(outcome.discounted_amount, coupon)
            if coupon is not None
            else _ZERO
        )
        taxable_amt = outcome.discounted_amount - coupon_amt
        gst_rate = gst_rate_for(product.category, config.gst_slabs)
        gst_amt = calculate_gst(taxable_amt, gst_rate)
        line_total = taxable_amt + gst_amt

        line_results.append(
            LineResult(
                product_id=product.id,
                product_name=product.name,
                category=product.category,
                quantity=line.quantity,
                unit_price=round_money(product.unit_price),
                gross_amount=outcome.gross_amount,
                applied_rule_ids=outcome.applied_rule_ids,
                discount_amount=outcome.discount_amount,
                discounted_amount=outcome.discounted_amount,
                coupon_amount=coupon_amt,
                taxable_amount=taxable_amt,
                gst_rate_percent=gst_rate,
                gst_amount=gst_amt,
                line_total=line_total,
            )
        )

    lines_tuple = tuple(line_results)
    return Invoice(
        lines=lines_tuple,
        gross_total=sum((lr.gross_amount for lr in lines_tuple), _ZERO),
        total_discount=sum((lr.discount_amount for lr in lines_tuple), _ZERO),
        subtotal_after_discount=sum(
            (lr.discounted_amount for lr in lines_tuple), _ZERO
        ),
        coupon_code=applied_coupon_code,
        total_coupon_discount=sum((lr.coupon_amount for lr in lines_tuple), _ZERO),
        taxable_total=sum((lr.taxable_amount for lr in lines_tuple), _ZERO),
        total_gst=sum((lr.gst_amount for lr in lines_tuple), _ZERO),
        grand_total=sum((lr.line_total for lr in lines_tuple), _ZERO),
    )
