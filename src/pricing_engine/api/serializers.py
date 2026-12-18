"""Pure JSON-ready serializers for pricing engine models and results."""

from decimal import Decimal
from typing import Any

from pricing_engine.dates_in import format_date_in
from pricing_engine.formatting_in import format_inr, format_inr_short
from pricing_engine.models import Coupon, Invoice, LineResult, Product
from pricing_engine.money import round_money

__all__ = [
    "money_field",
    "invoice_to_dict",
    "product_to_dict",
    "coupon_to_dict",
]


def money_field(amount: Decimal) -> dict[str, str]:
    """Serialize a monetary Decimal into value, display, and short INR strings.

    Args:
        amount: Monetary amount as a ``Decimal``.

    Returns:
        Dictionary with ``value`` (2-decimal string), ``display`` (full INR),
        and ``short`` (lakh/crore short form when >= 1 lakh).
    """
    rounded = round_money(amount)
    return {
        "value": str(rounded),
        "display": format_inr(rounded),
        "short": format_inr_short(rounded),
    }


def _line_result_to_dict(line: LineResult) -> dict[str, Any]:
    """Serialize a single LineResult into a JSON-safe dictionary."""
    return {
        "product_id": line.product_id,
        "product_name": line.product_name,
        "category": line.category,
        "quantity": line.quantity,
        "unit_price": money_field(line.unit_price),
        "gross_amount": money_field(line.gross_amount),
        "applied_rule_ids": list(line.applied_rule_ids),
        "discount_amount": money_field(line.discount_amount),
        "discounted_amount": money_field(line.discounted_amount),
        "coupon_amount": money_field(line.coupon_amount),
        "taxable_amount": money_field(line.taxable_amount),
        "gst_rate_percent": str(line.gst_rate_percent),
        "gst_amount": money_field(line.gst_amount),
        "line_total": money_field(line.line_total),
    }


def invoice_to_dict(invoice: Invoice, *, invoice_date: str) -> dict[str, Any]:
    """Serialize an :class:`Invoice` into the API response dictionary.

    Args:
        invoice: Calculated invoice domain object.
        invoice_date: Formatted ``DD/MM/YYYY`` invoice date string.

    Returns:
        JSON-serializable dictionary with ``invoice_date``, ``currency``,
        ``coupon_code``, ``lines``, and ``totals``.
    """
    return {
        "invoice_date": invoice_date,
        "currency": "INR",
        "coupon_code": invoice.coupon_code,
        "lines": [_line_result_to_dict(line) for line in invoice.lines],
        "totals": {
            "gross_total": money_field(invoice.gross_total),
            "total_discount": money_field(invoice.total_discount),
            "subtotal_after_discount": money_field(invoice.subtotal_after_discount),
            "total_coupon_discount": money_field(invoice.total_coupon_discount),
            "taxable_total": money_field(invoice.taxable_total),
            "total_gst": money_field(invoice.total_gst),
            "grand_total": money_field(invoice.grand_total),
        },
    }


def product_to_dict(product: Product, gst_rate_percent: Decimal) -> dict[str, Any]:
    """Serialize a :class:`Product` with its configured GST rate.

    Args:
        product: Catalog product.
        gst_rate_percent: GST rate percentage for the product's category.

    Returns:
        JSON-serializable product dictionary.
    """
    return {
        "id": product.id,
        "name": product.name,
        "category": product.category,
        "unit_price": money_field(product.unit_price),
        "gst_rate_percent": str(gst_rate_percent),
    }


def coupon_to_dict(coupon: Coupon, *, expired: bool) -> dict[str, Any]:
    """Serialize a :class:`Coupon` with its expiry status.

    Args:
        coupon: Configured coupon.
        expired: Whether the coupon is expired at the evaluation timestamp.

    Returns:
        JSON-serializable coupon dictionary.
    """
    return {
        "code": coupon.code,
        "percent": str(coupon.percent),
        "expiry_date": format_date_in(coupon.expiry_date),
        "min_order_value": money_field(coupon.min_order_value),
        "expired": expired,
    }
