"""Unit tests for pricing_engine.config.parser."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from pricing_engine.config import parse_config
from pricing_engine.exceptions import ConfigValidationError


def _valid_config_dict() -> dict[str, Any]:
    """Return a fresh, valid raw configuration dictionary."""
    return {
        "gst_slabs": {"seeds": 5},
        "products": [
            {
                "id": "P1",
                "name": "Wheat Seed",
                "category": "seeds",
                "unit_price": "500.00",
            }
        ],
        "discount_rules": [
            {
                "id": "LOYALTY",
                "name": "Loyalty",
                "percent": 10,
                "categories": ["seeds"],
                "priority": 10,
            }
        ],
        "coupons": [
            {
                "code": "rabi2026",
                "percent": 10,
                "expiry_date": "31/12/2026",
                "min_order_value": 1000,
            }
        ],
    }


def test_parse_config_missing_top_level_section() -> None:
    """parse_config rejects missing top-level sections."""
    data = _valid_config_dict()
    del data["coupons"]

    with pytest.raises(ConfigValidationError, match="coupons"):
        parse_config(data)


def test_parse_config_missing_required_field_names_section_item_field() -> None:
    """parse_config error names section, item, and field for missing fields."""
    data = _valid_config_dict()
    del data["discount_rules"][0]["percent"]

    with pytest.raises(
        ConfigValidationError,
        match=r"section 'discount_rules', item 'LOYALTY', field 'percent'",
    ):
        parse_config(data)


def test_parse_config_unknown_key_rejected() -> None:
    """parse_config rejects unknown keys (typos) in config objects."""
    data = _valid_config_dict()
    data["discount_rules"][0]["perecent"] = 10

    with pytest.raises(ConfigValidationError, match="perecent"):
        parse_config(data)


@pytest.mark.parametrize("bad_percent", [0, -1, 150, "abc", True, None])
def test_parse_config_invalid_percent_rejected(bad_percent: object) -> None:
    """parse_config rejects invalid discount rule percent values."""
    data = _valid_config_dict()
    data["discount_rules"][0]["percent"] = bad_percent

    with pytest.raises(ConfigValidationError, match="percent"):
        parse_config(data)


def test_parse_config_percent_100_accepted() -> None:
    """parse_config accepts percent 100."""
    data = _valid_config_dict()
    data["discount_rules"][0]["percent"] = 100

    cfg = parse_config(data)
    assert cfg.discount_rules[0].percent == Decimal("100")


def test_parse_config_negative_unit_price_rejected_and_str_accepted() -> None:
    """parse_config rejects negative unit_price and accepts numeric strings."""
    bad = _valid_config_dict()
    bad["products"][0]["unit_price"] = -10
    with pytest.raises(ConfigValidationError, match="unit_price"):
        parse_config(bad)

    good = _valid_config_dict()
    good["products"][0]["unit_price"] = "650.50"
    cfg = parse_config(good)
    assert cfg.products["P1"].unit_price == Decimal("650.50")


@pytest.mark.parametrize("bad_priority", [Decimal("1.5"), True, -1])
def test_parse_config_invalid_priority_rejected(bad_priority: object) -> None:
    """parse_config rejects fractional Decimals, bools, and negatives for priority."""
    data = _valid_config_dict()
    data["discount_rules"][0]["priority"] = bad_priority

    with pytest.raises(ConfigValidationError, match="priority"):
        parse_config(data)


@pytest.mark.parametrize(
    "bad_date",
    ["2026-12-31", "31/02/2026", "1/1/2026", 12345],
)
def test_parse_config_invalid_coupon_dates_rejected(bad_date: object) -> None:
    """parse_config rejects invalid coupon expiry date formats and calendar dates."""
    data = _valid_config_dict()
    data["coupons"][0]["expiry_date"] = bad_date

    with pytest.raises(ConfigValidationError, match="expiry_date"):
        parse_config(data)


def test_parse_config_valid_date_and_coupon_uppercase_normalisation() -> None:
    """parse_config accepts DD/MM/YYYY dates and normalises coupon codes to uppercase."""
    data = _valid_config_dict()
    cfg = parse_config(data)

    assert "RABI2026" in cfg.coupons
    assert cfg.coupons["RABI2026"].code == "RABI2026"
    assert cfg.coupons["RABI2026"].expiry_date == date(2026, 12, 31)
