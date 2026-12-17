"""Unit tests for pricing_engine.engine.gst."""

from decimal import Decimal
from pathlib import Path

import pytest

from pricing_engine.config import load_config
from pricing_engine.engine.gst import calculate_gst, gst_rate_for
from pricing_engine.exceptions import ConfigValidationError


@pytest.mark.parametrize(
    ("taxable", "rate", "expected"),
    [
        ("1000.00", "5", "50.00"),
        ("1000.00", "12", "120.00"),
        ("1000.00", "18", "180.00"),
        ("1000.00", "0", "0.00"),
        ("10.10", "5", "0.51"),
        ("567450.00", "18", "102141.00"),
    ],
)
def test_calculate_gst_rates_half_up_and_large_amounts(
    taxable: str,
    rate: str,
    expected: str,
) -> None:
    """calculate_gst computes exact ROUND_HALF_UP GST for all rates and scales."""
    assert calculate_gst(Decimal(taxable), Decimal(rate)) == Decimal(expected)


def test_gst_rate_for_sample_config_categories_and_unknown() -> None:
    """gst_rate_for returns configured rates and rejects unknown categories."""
    cfg = load_config(Path("data/sample_config.json"))

    assert gst_rate_for("seeds", cfg.gst_slabs) == Decimal("5")
    assert gst_rate_for("fertilizer", cfg.gst_slabs) == Decimal("5")
    assert gst_rate_for("small_tools", cfg.gst_slabs) == Decimal("12")
    assert gst_rate_for("heavy_machinery", cfg.gst_slabs) == Decimal("18")

    with pytest.raises(ConfigValidationError, match="pesticides"):
        gst_rate_for("pesticides", cfg.gst_slabs)
