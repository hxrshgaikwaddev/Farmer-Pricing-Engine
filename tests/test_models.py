"""Unit tests for pricing_engine.models."""

from dataclasses import FrozenInstanceError
from datetime import date, datetime
from decimal import Decimal

import pytest

from pricing_engine.exceptions import ConfigValidationError, InvalidCartError
from pricing_engine.models import (
    CartLine,
    Coupon,
    DiscountRule,
    GSTSlab,
    Product,
)


def test_valid_models_can_be_created() -> None:
    """Valid Product, CartLine, DiscountRule, Coupon, and GSTSlab construct cleanly."""
    product = Product(
        id="SEED-1",
        name="Wheat Seed",
        category="seeds",
        unit_price=Decimal("2200.00"),
    )
    line = CartLine(product_id="SEED-1", quantity=3)
    rule = DiscountRule(
        id="R1",
        name="Seasonal",
        percent=Decimal("10"),
        categories=("seeds",),
        product_ids=(),
        priority=1,
        exclusive=False,
    )
    coupon = Coupon(
        code="RABI2026",
        percent=Decimal("10"),
        expiry_date=date(2026, 12, 31),
        min_order_value=Decimal("10000"),
    )
    slab = GSTSlab(category="seeds", rate_percent=Decimal("5"))

    assert product.id == "SEED-1"
    assert line.quantity == 3
    assert rule.percent == Decimal("10")
    assert coupon.expiry_date == date(2026, 12, 31)
    assert slab.rate_percent == Decimal("5")


def test_product_negative_price_rejected() -> None:
    """Product rejects negative unit_price with ConfigValidationError."""
    with pytest.raises(ConfigValidationError, match="Product.unit_price"):
        Product(
            id="P1",
            name="Item",
            category="seeds",
            unit_price=Decimal("-0.01"),
        )


@pytest.mark.parametrize("bad_qty", [0, -1, 2.5, True])
def test_cart_line_invalid_quantity_rejected(bad_qty: object) -> None:
    """CartLine rejects zero, negative, float, and bool quantities."""
    with pytest.raises(InvalidCartError, match="CartLine.quantity"):
        CartLine(product_id="P1", quantity=bad_qty)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "bad_percent",
    [Decimal("0"), Decimal("-5"), Decimal("100.01")],
)
def test_discount_rule_invalid_percent_rejected(bad_percent: Decimal) -> None:
    """DiscountRule rejects percent <= 0 or > 100."""
    with pytest.raises(ConfigValidationError, match="DiscountRule.percent"):
        DiscountRule(
            id="R1",
            name="Bad",
            percent=bad_percent,
            categories=("seeds",),
            product_ids=(),
            priority=1,
        )


def test_discount_rule_percent_100_accepted() -> None:
    """DiscountRule accepts 100% discount."""
    rule = DiscountRule(
        id="R100",
        name="Free",
        percent=Decimal("100"),
        categories=("seeds",),
        product_ids=(),
        priority=0,
    )
    assert rule.percent == Decimal("100")


@pytest.mark.parametrize("bad_priority", [True, -1])
def test_discount_rule_invalid_priority_rejected(bad_priority: object) -> None:
    """DiscountRule rejects bool or negative priority."""
    with pytest.raises(ConfigValidationError, match="DiscountRule.priority"):
        DiscountRule(
            id="R1",
            name="Bad Priority",
            percent=Decimal("10"),
            categories=("seeds",),
            product_ids=(),
            priority=bad_priority,  # type: ignore[arg-type]
        )


def test_discount_rule_requires_category_or_product_id() -> None:
    """DiscountRule rejects rules with neither categories nor product_ids."""
    with pytest.raises(ConfigValidationError, match="DiscountRule"):
        DiscountRule(
            id="R1",
            name="Empty Target",
            percent=Decimal("10"),
            categories=(),
            product_ids=(),
            priority=1,
        )


def test_discount_rule_matches_by_category_product_id_and_non_matching() -> None:
    """DiscountRule.matches matches by category or product_id and rejects others."""
    seeds_product = Product("P1", "Wheat", "seeds", Decimal("100"))
    tractor_product = Product("TRACTOR-1", "Tractor", "heavy_machinery", Decimal("500000"))
    fert_product = Product("F1", "Urea", "fertilizer", Decimal("250"))

    cat_rule = DiscountRule(
        id="R-CAT",
        name="Seeds Rule",
        percent=Decimal("10"),
        categories=("seeds",),
        product_ids=(),
        priority=1,
    )
    prod_rule = DiscountRule(
        id="R-PROD",
        name="Tractor Rule",
        percent=Decimal("5"),
        categories=(),
        product_ids=("TRACTOR-1",),
        priority=1,
    )

    assert cat_rule.matches(seeds_product) is True
    assert cat_rule.matches(fert_product) is False
    assert prod_rule.matches(tractor_product) is True
    assert prod_rule.matches(seeds_product) is False


def test_coupon_with_datetime_instead_of_date_rejected() -> None:
    """Coupon rejects datetime objects for expiry_date."""
    with pytest.raises(ConfigValidationError, match="Coupon.expiry_date"):
        Coupon(
            code="SAVE10",
            percent=Decimal("10"),
            expiry_date=datetime(2026, 12, 31, 23, 59),
            min_order_value=Decimal("0"),
        )


def test_models_are_frozen() -> None:
    """Frozen dataclasses raise FrozenInstanceError on attribute assignment."""
    product = Product("P1", "Wheat", "seeds", Decimal("100"))
    line = CartLine("P1", 2)
    slab = GSTSlab("seeds", Decimal("5"))

    with pytest.raises(FrozenInstanceError):
        product.unit_price = Decimal("200")  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        line.quantity = 5  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        slab.rate_percent = Decimal("12")  # type: ignore[misc]
