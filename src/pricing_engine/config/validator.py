"""Cross-reference and completeness validator for PricingConfig."""

from pricing_engine.exceptions import ConfigValidationError
from pricing_engine.models import PricingConfig

__all__ = ["validate_config"]


def validate_config(config: PricingConfig) -> None:
    """Validate cross-section references and uniqueness in a PricingConfig.

    Args:
        config: Parsed :class:`PricingConfig` instance to verify.

    Raises:
        ConfigValidationError: If required sections are empty, references point
            to undefined categories or products, or duplicate identifiers exist.
    """
    if not config.gst_slabs:
        raise ConfigValidationError("section 'gst_slabs' must not be empty.")
    if not config.products:
        raise ConfigValidationError("section 'products' must not be empty.")

    seen_products: set[str] = set()
    for key, product in config.products.items():
        if product.id in seen_products or key != product.id:
            raise ConfigValidationError(
                f"section 'products', item {product.id!r}: duplicate or mismatched product id."
            )
        seen_products.add(product.id)
        if product.category not in config.gst_slabs:
            raise ConfigValidationError(
                f"category {product.category!r} of product {product.id!r} has no GST rate."
            )

    seen_rules: set[str] = set()
    for rule in config.discount_rules:
        if rule.id in seen_rules:
            raise ConfigValidationError(
                f"section 'discount_rules', item {rule.id!r}: duplicate rule id."
            )
        seen_rules.add(rule.id)

        for category in rule.categories:
            if category not in config.gst_slabs:
                raise ConfigValidationError(
                    f"section 'discount_rules', item {rule.id!r}, field 'categories': "
                    f"unknown category {category!r} not found in gst_slabs."
                )

        for product_id in rule.product_ids:
            if product_id not in config.products:
                raise ConfigValidationError(
                    f"section 'discount_rules', item {rule.id!r}, field 'product_ids': "
                    f"unknown product id {product_id!r} not found in products."
                )

    seen_coupons: set[str] = set()
    for key, coupon in config.coupons.items():
        upper_code = coupon.code.upper()
        if upper_code in seen_coupons or key != upper_code:
            raise ConfigValidationError(
                f"section 'coupons', item {coupon.code!r}: duplicate or non-normalized coupon code."
            )
        seen_coupons.add(upper_code)
