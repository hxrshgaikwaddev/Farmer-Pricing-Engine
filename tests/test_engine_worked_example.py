"""Worked end-to-end calculation test composing engine building blocks."""

from datetime import datetime
from decimal import Decimal
from pathlib import Path

from pricing_engine.config import load_config
from pricing_engine.dates_in import IST
from pricing_engine.engine import (
    calculate_gst,
    coupon_discount_amount,
    discount_line,
    find_coupon,
    gst_rate_for,
    validate_coupon,
)


def test_worked_example_with_sample_config() -> None:
    """Verify full manual composition on 10xSEED-WHEAT + 1xMACH-TRACTOR + RABI2026."""
    cfg = load_config(Path("data/sample_config.json"))
    fixed_now = datetime(2026, 12, 17, 12, 0, tzinfo=IST)

    wheat_disc = discount_line(cfg.products["SEED-WHEAT"], 10, cfg.discount_rules)
    tractor_disc = discount_line(cfg.products["MACH-TRACTOR"], 1, cfg.discount_rules)

    assert wheat_disc.gross_amount == Decimal("22000.00")
    assert wheat_disc.applied_rule_ids == ("SEASON-SEEDS", "LOYALTY")
    assert wheat_disc.discount_amount == Decimal("3190.00")
    assert wheat_disc.discounted_amount == Decimal("18810.00")

    assert tractor_disc.gross_amount == Decimal("650000.00")
    assert tractor_disc.applied_rule_ids == ("TRACTOR-FESTIVE",)
    assert tractor_disc.discount_amount == Decimal("19500.00")
    assert tractor_disc.discounted_amount == Decimal("630500.00")

    subtotal_after_discount = (
        wheat_disc.discounted_amount + tractor_disc.discounted_amount
    )
    assert subtotal_after_discount == Decimal("649310.00")

    coupon = find_coupon("RABI2026", cfg.coupons)
    validate_coupon(coupon, subtotal_after_discount, now=fixed_now)

    wheat_coupon = coupon_discount_amount(wheat_disc.discounted_amount, coupon)
    tractor_coupon = coupon_discount_amount(tractor_disc.discounted_amount, coupon)
    assert wheat_coupon == Decimal("1881.00")
    assert tractor_coupon == Decimal("63050.00")

    wheat_taxable = wheat_disc.discounted_amount - wheat_coupon
    tractor_taxable = tractor_disc.discounted_amount - tractor_coupon
    assert wheat_taxable == Decimal("16929.00")
    assert tractor_taxable == Decimal("567450.00")

    wheat_gst_rate = gst_rate_for(cfg.products["SEED-WHEAT"].category, cfg.gst_slabs)
    tractor_gst_rate = gst_rate_for(
        cfg.products["MACH-TRACTOR"].category, cfg.gst_slabs
    )
    assert wheat_gst_rate == Decimal("5")
    assert tractor_gst_rate == Decimal("18")

    wheat_gst = calculate_gst(wheat_taxable, wheat_gst_rate)
    tractor_gst = calculate_gst(tractor_taxable, tractor_gst_rate)
    assert wheat_gst == Decimal("846.45")
    assert tractor_gst == Decimal("102141.00")

    wheat_total = wheat_taxable + wheat_gst
    tractor_total = tractor_taxable + tractor_gst
    assert wheat_total == Decimal("17775.45")
    assert tractor_total == Decimal("669591.00")

    gross_total = wheat_disc.gross_amount + tractor_disc.gross_amount
    total_coupon = wheat_coupon + tractor_coupon
    taxable_total = wheat_taxable + tractor_taxable
    total_gst = wheat_gst + tractor_gst
    grand_total = wheat_total + tractor_total

    assert gross_total == Decimal("672000.00")
    assert total_coupon == Decimal("64931.00")
    assert taxable_total == Decimal("584379.00")
    assert total_gst == Decimal("102987.45")
    assert grand_total == Decimal("687366.45")


def test_sample_tool_sickle_exclusive_discount() -> None:
    """10 x TOOL-SICKLE applies exclusive 15% TOOLS-CLEARANCE rule."""
    cfg = load_config(Path("data/sample_config.json"))
    out = discount_line(cfg.products["TOOL-SICKLE"], 10, cfg.discount_rules)

    assert out.gross_amount == Decimal("1800.00")
    assert out.applied_rule_ids == ("TOOLS-CLEARANCE",)
    assert out.discount_amount == Decimal("270.00")
    assert out.discounted_amount == Decimal("1530.00")
