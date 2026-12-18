"""Unit and integration tests for pricing_engine.engine.pipeline."""

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from pricing_engine.config import load_config
from pricing_engine.engine import merge_cart_lines, price_cart
from pricing_engine.exceptions import (
    CouponExpiredError,
    CouponMinimumNotMetError,
    CouponNotFoundError,
    InvalidCartError,
    UnknownProductError,
)
from pricing_engine.models import (
    CartLine,
    Coupon,
    DiscountRule,
    GSTSlab,
    PricingConfig,
    Product,
)

FIXED_NOW = datetime(2026, 12, 18, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
SAMPLE_CONFIG_PATH = Path("data/sample_config.json")


@pytest.fixture
def sample_config() -> PricingConfig:
    """Load the sample FPO configuration."""
    return load_config(SAMPLE_CONFIG_PATH)


def test_worked_example_full_pipeline(sample_config: PricingConfig) -> None:
    """10 x SEED-WHEAT + 1 x MACH-TRACTOR with RABI2026 produces exact invoice."""
    lines = [CartLine("SEED-WHEAT", 10), CartLine("MACH-TRACTOR", 1)]
    inv = price_cart(lines, sample_config, coupon_code="RABI2026", now=FIXED_NOW)

    assert inv.coupon_code == "RABI2026"
    assert len(inv.lines) == 2

    wheat, tractor = inv.lines
    assert wheat.gross_amount == Decimal("22000.00")
    assert wheat.applied_rule_ids == ("SEASON-SEEDS", "LOYALTY")
    assert wheat.discount_amount == Decimal("3190.00")
    assert wheat.discounted_amount == Decimal("18810.00")
    assert wheat.coupon_amount == Decimal("1881.00")
    assert wheat.taxable_amount == Decimal("16929.00")
    assert wheat.gst_rate_percent == Decimal("5")
    assert wheat.gst_amount == Decimal("846.45")
    assert wheat.line_total == Decimal("17775.45")

    assert tractor.gross_amount == Decimal("650000.00")
    assert tractor.applied_rule_ids == ("TRACTOR-FESTIVE",)
    assert tractor.discount_amount == Decimal("19500.00")
    assert tractor.discounted_amount == Decimal("630500.00")
    assert tractor.coupon_amount == Decimal("63050.00")
    assert tractor.taxable_amount == Decimal("567450.00")
    assert tractor.gst_rate_percent == Decimal("18")
    assert tractor.gst_amount == Decimal("102141.00")
    assert tractor.line_total == Decimal("669591.00")

    assert inv.gross_total == Decimal("672000.00")
    assert inv.total_discount == Decimal("22690.00")
    assert inv.subtotal_after_discount == Decimal("649310.00")
    assert inv.total_coupon_discount == Decimal("64931.00")
    assert inv.taxable_total == Decimal("584379.00")
    assert inv.total_gst == Decimal("102987.45")
    assert inv.grand_total == Decimal("687366.45")


def test_no_coupon_sets_none_and_zero_coupon_amounts(
    sample_config: PricingConfig,
) -> None:
    """When coupon_code is None, coupon_code is None and coupon amounts are 0.00."""
    inv = price_cart([CartLine("SEED-WHEAT", 1)], sample_config, now=FIXED_NOW)

    assert inv.coupon_code is None
    assert inv.total_coupon_discount == Decimal("0.00")
    assert all(lr.coupon_amount == Decimal("0.00") for lr in inv.lines)


def test_fert_urea_no_coupon_half_up_gst(sample_config: PricingConfig) -> None:
    """3 x FERT-UREA without coupon rounds GST half-up to 36.08."""
    inv = price_cart([CartLine("FERT-UREA", 3)], sample_config, now=FIXED_NOW)
    line = inv.lines[0]

    assert line.discount_amount == Decimal("77.95")
    assert line.discounted_amount == Decimal("721.55")
    assert line.gst_amount == Decimal("36.08")
    assert line.line_total == Decimal("757.63")


def test_tool_sickle_exclusive_rule_no_coupon(sample_config: PricingConfig) -> None:
    """10 x TOOL-SICKLE applies exclusive rule alone and computes 12% GST."""
    inv = price_cart([CartLine("TOOL-SICKLE", 10)], sample_config, now=FIXED_NOW)
    line = inv.lines[0]

    assert line.applied_rule_ids == ("TOOLS-CLEARANCE",)
    assert line.gross_amount == Decimal("1800.00")
    assert line.discount_amount == Decimal("270.00")
    assert line.discounted_amount == Decimal("1530.00")
    assert line.gst_amount == Decimal("183.60")
    assert line.line_total == Decimal("1713.60")


def test_tool_sickle_with_kisan5_coupon(sample_config: PricingConfig) -> None:
    """40 x TOOL-SICKLE with KISAN5 applies exclusive rule then 5% coupon."""
    inv = price_cart(
        [CartLine("TOOL-SICKLE", 40)],
        sample_config,
        coupon_code="KISAN5",
        now=FIXED_NOW,
    )
    line = inv.lines[0]

    assert line.coupon_amount == Decimal("306.00")
    assert line.taxable_amount == Decimal("5814.00")
    assert line.gst_amount == Decimal("697.68")
    assert line.line_total == Decimal("6511.68")


def test_product_with_no_matching_rule_keeps_gross() -> None:
    """Custom config with no matching discount rule sets discounted == gross."""
    cfg = PricingConfig(
        products={"P1": Product("P1", "Plain Seed", "seeds", Decimal("400.00"))},
        gst_slabs={"seeds": GSTSlab("seeds", Decimal("5"))},
        discount_rules=(),
        coupons={},
    )
    inv = price_cart([CartLine("P1", 2)], cfg, now=FIXED_NOW)
    line = inv.lines[0]

    assert line.discount_amount == Decimal("0.00")
    assert line.discounted_amount == line.gross_amount == Decimal("800.00")


def test_hundred_percent_coupon_gives_zero_taxable_and_gst() -> None:
    """100% coupon results in 0.00 taxable, 0.00 GST, and 0.00 line total."""
    cfg = PricingConfig(
        products={"P1": Product("P1", "Seed", "seeds", Decimal("500.00"))},
        gst_slabs={"seeds": GSTSlab("seeds", Decimal("5"))},
        discount_rules=(),
        coupons={
            "FREE100": Coupon("FREE100", Decimal("100"), date(2026, 12, 31), Decimal("0"))
        },
    )
    inv = price_cart([CartLine("P1", 2)], cfg, coupon_code="FREE100", now=FIXED_NOW)
    line = inv.lines[0]

    assert line.taxable_amount == Decimal("0.00")
    assert line.gst_amount == Decimal("0.00")
    assert line.line_total == Decimal("0.00")


def test_coupon_code_whitespace_and_case_normalised(
    sample_config: PricingConfig,
) -> None:
    """Lowercase coupon with spaces works and normalises invoice.coupon_code."""
    inv = price_cart(
        [CartLine("SEED-WHEAT", 10)],
        sample_config,
        coupon_code="  rabi2026  ",
        now=FIXED_NOW,
    )
    assert inv.coupon_code == "RABI2026"


def test_coupon_minimum_checked_after_product_discounts() -> None:
    """Coupon minimum is evaluated against post-product-discount subtotal."""
    cfg = PricingConfig(
        products={"P1": Product("P1", "Seed", "seeds", Decimal("1000.00"))},
        gst_slabs={"seeds": GSTSlab("seeds", Decimal("5"))},
        discount_rules=(
            DiscountRule("R10", "10% off", Decimal("10"), ("seeds",), (), 1),
        ),
        coupons={
            "MIN950": Coupon("MIN950", Decimal("10"), date(2026, 12, 31), Decimal("950")),
            "MIN900": Coupon("MIN900", Decimal("10"), date(2026, 12, 31), Decimal("900")),
        },
    )
    # Gross is 1000.00 (>= 950), but discounted is 900.00 (< 950)
    with pytest.raises(CouponMinimumNotMetError):
        price_cart([CartLine("P1", 1)], cfg, coupon_code="MIN950", now=FIXED_NOW)

    # Discounted 900.00 == 900.00 minimum passes
    inv = price_cart([CartLine("P1", 1)], cfg, coupon_code="MIN900", now=FIXED_NOW)
    assert inv.coupon_code == "MIN900"


@pytest.mark.parametrize(
    ("code", "exc_type"),
    [
        ("OLD2025", CouponExpiredError),
        ("NOPE", CouponNotFoundError),
        ("", CouponNotFoundError),
        ("   ", CouponNotFoundError),
    ],
)
def test_coupon_error_cases(
    sample_config: PricingConfig,
    code: str,
    exc_type: type[Exception],
) -> None:
    """Expired, unknown, and blank coupon codes raise expected CouponError."""
    with pytest.raises(exc_type):
        price_cart([CartLine("SEED-WHEAT", 10)], sample_config, coupon_code=code, now=FIXED_NOW)


def test_rabi2026_ist_midnight_expiry_boundary(sample_config: PricingConfig) -> None:
    """RABI2026 is valid at 31/12/2026 23:59 IST and expired at 01/01/2027 00:00 IST."""
    ist = ZoneInfo("Asia/Kolkata")
    valid_dt = datetime(2026, 12, 31, 23, 59, tzinfo=ist)
    expired_dt = datetime(2027, 1, 1, 0, 0, tzinfo=ist)

    inv = price_cart(
        [CartLine("SEED-WHEAT", 10)],
        sample_config,
        coupon_code="RABI2026",
        now=valid_dt,
    )
    assert inv.coupon_code == "RABI2026"

    with pytest.raises(CouponExpiredError):
        price_cart(
            [CartLine("SEED-WHEAT", 10)],
            sample_config,
            coupon_code="RABI2026",
            now=expired_dt,
        )


def test_empty_cart_unknown_product_and_merge_cart_lines(
    sample_config: PricingConfig,
) -> None:
    """Empty cart, unknown product, and duplicate line merging behave as specified."""
    with pytest.raises(InvalidCartError):
        price_cart([], sample_config, now=FIXED_NOW)

    with pytest.raises(UnknownProductError) as exc_info:
        price_cart([CartLine("MISSING-1", 1)], sample_config, now=FIXED_NOW)
    assert isinstance(exc_info.value, InvalidCartError)
    assert "MISSING-1" in str(exc_info.value)

    merged = merge_cart_lines(
        [
            CartLine("SEED-WHEAT", 2),
            CartLine("FERT-UREA", 1),
            CartLine(" SEED-WHEAT ", 3),
        ]
    )
    assert merged == (CartLine("SEED-WHEAT", 5), CartLine("FERT-UREA", 1))


@pytest.mark.parametrize(
    ("items", "coupon"),
    [
        ([("SEED-WHEAT", 10), ("MACH-TRACTOR", 1)], "RABI2026"),
        ([("FERT-UREA", 3)], None),
        ([("TOOL-SICKLE", 40), ("SEED-PADDY", 5)], "KISAN5"),
        ([("MACH-THRESHER", 2), ("FERT-DAP", 7), ("TOOL-SPRAYER", 3)], None),
    ],
)
def test_invoice_and_line_invariants(
    sample_config: PricingConfig,
    items: list[tuple[str, int]],
    coupon: str | None,
) -> None:
    """Accounting invariants hold across diverse carts with and without coupons."""
    lines = [CartLine(pid, qty) for pid, qty in items]
    inv = price_cart(lines, sample_config, coupon_code=coupon, now=FIXED_NOW)

    for lr in inv.lines:
        assert lr.gross_amount - lr.discount_amount == lr.discounted_amount
        assert lr.discounted_amount - lr.coupon_amount == lr.taxable_amount
        assert lr.taxable_amount + lr.gst_amount == lr.line_total

    assert inv.gross_total == sum((lr.gross_amount for lr in inv.lines), Decimal("0.00"))
    assert inv.total_discount == sum((lr.discount_amount for lr in inv.lines), Decimal("0.00"))
    assert inv.subtotal_after_discount == sum(
        (lr.discounted_amount for lr in inv.lines), Decimal("0.00")
    )
    assert inv.total_coupon_discount == sum(
        (lr.coupon_amount for lr in inv.lines), Decimal("0.00")
    )
    assert inv.taxable_total == sum((lr.taxable_amount for lr in inv.lines), Decimal("0.00"))
    assert inv.total_gst == sum((lr.gst_amount for lr in inv.lines), Decimal("0.00"))
    assert inv.grand_total == sum((lr.line_total for lr in inv.lines), Decimal("0.00"))
    assert inv.grand_total == inv.taxable_total + inv.total_gst


def test_large_crore_cart_exact_decimal_no_floats(
    sample_config: PricingConfig,
) -> None:
    """100 x MACH-TRACTOR with RABI2026 computes exact crore-scale Decimals."""
    inv = price_cart(
        [CartLine("MACH-TRACTOR", 100)],
        sample_config,
        coupon_code="RABI2026",
        now=FIXED_NOW,
    )

    assert inv.grand_total == Decimal("66959100.00")
    assert isinstance(inv.grand_total, Decimal)
    for lr in inv.lines:
        assert not isinstance(lr.unit_price, float)
        assert not isinstance(lr.line_total, float)


def test_price_cart_does_not_mutate_inputs(sample_config: PricingConfig) -> None:
    """price_cart leaves input lines list and config intact."""
    lines = [CartLine("SEED-WHEAT", 2), CartLine("SEED-WHEAT", 3)]
    snapshot = list(lines)
    product_count = len(sample_config.products)

    price_cart(lines, sample_config, coupon_code="KISAN5", now=FIXED_NOW)

    assert lines == snapshot
    assert len(sample_config.products) == product_count
