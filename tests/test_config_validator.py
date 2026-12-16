"""Unit tests for pricing_engine.config.validator and duplicate checks."""

from typing import Any

import pytest

from pricing_engine.config import parse_config, validate_config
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
                "unit_price": 500,
            }
        ],
        "discount_rules": [
            {
                "id": "R1",
                "name": "Seeds Promo",
                "percent": 10,
                "categories": ["seeds"],
                "priority": 10,
            }
        ],
        "coupons": [
            {
                "code": "SAVE10",
                "percent": 10,
                "expiry_date": "31/12/2026",
                "min_order_value": 1000,
            }
        ],
    }


def test_validator_rejects_product_with_missing_gst_slab() -> None:
    """validate_config rejects products whose category has no GST slab."""
    data = _valid_config_dict()
    data["products"][0]["category"] = "fertilizer"
    cfg = parse_config(data)

    with pytest.raises(
        ConfigValidationError,
        match=r"category 'fertilizer' of product 'P1' has no GST rate",
    ):
        validate_config(cfg)


def test_validator_rejects_rule_with_unknown_category() -> None:
    """validate_config rejects discount rules referencing an unknown category."""
    data = _valid_config_dict()
    data["discount_rules"][0]["categories"] = ["unknown_cat"]
    cfg = parse_config(data)

    with pytest.raises(ConfigValidationError, match="unknown_cat"):
        validate_config(cfg)


def test_validator_rejects_rule_with_unknown_product_id() -> None:
    """validate_config rejects discount rules referencing an unknown product_id."""
    data = _valid_config_dict()
    data["discount_rules"][0] = {
        "id": "R1",
        "name": "Missing Product Rule",
        "percent": 10,
        "product_ids": ["NO-SUCH-PROD"],
        "priority": 10,
    }
    cfg = parse_config(data)

    with pytest.raises(ConfigValidationError, match="NO-SUCH-PROD"):
        validate_config(cfg)


def test_duplicate_product_ids_rejected() -> None:
    """Duplicate product IDs are rejected."""
    data = _valid_config_dict()
    data["products"].append(
        {
            "id": "P1",
            "name": "Duplicate Seed",
            "category": "seeds",
            "unit_price": 600,
        }
    )

    with pytest.raises(ConfigValidationError, match="duplicate product id"):
        parse_config(data)


def test_duplicate_rule_ids_rejected() -> None:
    """Duplicate discount rule IDs are rejected."""
    data = _valid_config_dict()
    data["discount_rules"].append(
        {
            "id": "R1",
            "name": "Duplicate Rule",
            "percent": 5,
            "categories": ["seeds"],
            "priority": 20,
        }
    )

    with pytest.raises(ConfigValidationError, match="duplicate rule id"):
        parse_config(data)


def test_duplicate_coupon_codes_case_insensitive_rejected() -> None:
    """Duplicate coupon codes differing only in case are rejected."""
    data = _valid_config_dict()
    data["coupons"].append(
        {
            "code": "save10",
            "percent": 5,
            "expiry_date": "31/12/2026",
            "min_order_value": 500,
        }
    )

    with pytest.raises(ConfigValidationError, match="duplicate coupon code"):
        parse_config(data)


def test_validator_rejects_empty_products_and_empty_gst_slabs() -> None:
    """validate_config rejects empty products or empty gst_slabs."""
    no_products = _valid_config_dict()
    no_products["products"] = []
    no_products["discount_rules"] = []
    with pytest.raises(ConfigValidationError, match="products"):
        validate_config(parse_config(no_products))

    no_slabs = _valid_config_dict()
    no_slabs["gst_slabs"] = {}
    no_slabs["products"] = []
    no_slabs["discount_rules"] = []
    with pytest.raises(ConfigValidationError, match="gst_slabs"):
        validate_config(parse_config(no_slabs))
