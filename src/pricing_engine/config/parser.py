"""Parser that converts raw JSON config dicts into validated domain models."""

from datetime import date
from decimal import Decimal
from typing import Any

from pricing_engine.dates_in import parse_date_in
from pricing_engine.exceptions import (
    ConfigValidationError,
    InvalidDateError,
    InvalidMoneyError,
)
from pricing_engine.models import (
    Coupon,
    DiscountRule,
    GSTSlab,
    PricingConfig,
    Product,
)
from pricing_engine.money import to_decimal

__all__ = ["parse_config"]

_TOP_LEVEL_KEYS = frozenset({"gst_slabs", "products", "discount_rules", "coupons"})
_PRODUCT_KEYS = frozenset({"id", "name", "category", "unit_price"})
_RULE_REQUIRED_KEYS = frozenset({"id", "name", "percent", "priority"})
_RULE_ALLOWED_KEYS = frozenset(
    {"id", "name", "percent", "categories", "product_ids", "priority", "exclusive"}
)
_COUPON_KEYS = frozenset({"code", "percent", "expiry_date", "min_order_value"})
_HUNDRED = Decimal("100")


def _format_ctx(section: str, item: str, field: str | None = None) -> str:
    """Format a structured error prefix naming section, item, and optional field."""
    item_label = f"item {item}" if item.startswith("#") else f"item {item!r}"
    if field is None:
        return f"section {section!r}, {item_label}"
    return f"section {section!r}, {item_label}, field {field!r}"


def _item_label(raw: Any, key: str, index: int) -> str:
    """Extract a readable item label from a raw dict, falling back to 1-based index."""
    if isinstance(raw, dict):
        candidate = raw.get(key)
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
    return f"#{index + 1}"


def _check_keys(
    obj: dict[str, Any],
    required: frozenset[str],
    allowed: frozenset[str],
    section: str,
    item: str,
) -> None:
    """Ensure all required keys are present and no unknown keys exist."""
    missing = sorted(required - obj.keys())
    if missing:
        raise ConfigValidationError(
            f"{_format_ctx(section, item, missing[0])}: missing required field."
        )
    unknown = sorted(obj.keys() - allowed)
    if unknown:
        raise ConfigValidationError(
            f"{_format_ctx(section, item, unknown[0])}: unknown field is not allowed."
        )


def _read_str(value: Any, section: str, item: str, field: str) -> str:
    """Read and strip a non-empty string field."""
    if not isinstance(value, str) or not value.strip():
        raise ConfigValidationError(
            f"{_format_ctx(section, item, field)}: "
            f"expected a non-empty string, got {value!r}."
        )
    return value.strip()


def _read_decimal(value: Any, section: str, item: str, field: str) -> Decimal:
    """Read a numeric field as a finite Decimal using to_decimal."""
    try:
        return to_decimal(value)
    except InvalidMoneyError as exc:
        raise ConfigValidationError(
            f"{_format_ctx(section, item, field)}: {exc}"
        ) from exc


def _read_percent(
    value: Any,
    section: str,
    item: str,
    field: str,
    *,
    allow_zero: bool = False,
) -> Decimal:
    """Read a percentage Decimal and validate its bounds."""
    pct = _read_decimal(value, section, item, field)
    if allow_zero:
        if pct < 0 or pct > _HUNDRED:
            raise ConfigValidationError(
                f"{_format_ctx(section, item, field)}: "
                f"expected a number between 0 and 100 inclusive, got {str(value)!r}."
            )
    elif pct <= 0 or pct > _HUNDRED:
        raise ConfigValidationError(
            f"{_format_ctx(section, item, field)}: "
            f"expected a number greater than 0 and at most 100, got {str(value)!r}."
        )
    return pct


def _read_int(value: Any, section: str, item: str, field: str) -> int:
    """Read a non-negative integer, rejecting bools and fractional Decimals."""
    if isinstance(value, bool):
        raise ConfigValidationError(
            f"{_format_ctx(section, item, field)}: "
            f"expected an integer (not bool), got {value!r}."
        )
    if isinstance(value, int):
        result = value
    elif isinstance(value, Decimal):
        if not value.is_finite() or value != value.to_integral_value():
            raise ConfigValidationError(
                f"{_format_ctx(section, item, field)}: "
                f"expected an integer without fractional part, got {value!r}."
            )
        result = int(value)
    else:
        raise ConfigValidationError(
            f"{_format_ctx(section, item, field)}: "
            f"expected an integer, got {value!r}."
        )

    if result < 0:
        raise ConfigValidationError(
            f"{_format_ctx(section, item, field)}: "
            f"expected a non-negative integer, got {result!r}."
        )
    return result


def _read_bool(value: Any, section: str, item: str, field: str) -> bool:
    """Read a strict boolean field."""
    if not isinstance(value, bool):
        raise ConfigValidationError(
            f"{_format_ctx(section, item, field)}: "
            f"expected a boolean, got {value!r}."
        )
    return value


def _read_str_tuple(
    value: Any,
    section: str,
    item: str,
    field: str,
) -> tuple[str, ...]:
    """Read a list of non-empty strings as a tuple."""
    if not isinstance(value, list):
        raise ConfigValidationError(
            f"{_format_ctx(section, item, field)}: "
            f"expected a list of strings, got {value!r}."
        )
    cleaned: list[str] = []
    for element in value:
        cleaned.append(_read_str(element, section, item, field))
    return tuple(cleaned)


def _read_date(value: Any, section: str, item: str, field: str) -> date:
    """Read a strict DD/MM/YYYY date string."""
    raw_str = _read_str(value, section, item, field)
    try:
        return parse_date_in(raw_str)
    except InvalidDateError as exc:
        raise ConfigValidationError(
            f"{_format_ctx(section, item, field)}: {exc}"
        ) from exc


def _parse_gst_slabs(raw_slabs: Any) -> dict[str, GSTSlab]:
    """Parse the gst_slabs mapping into GSTSlab models."""
    section = "gst_slabs"
    if not isinstance(raw_slabs, dict):
        raise ConfigValidationError(
            f"section {section!r}: expected an object mapping category to rate."
        )

    slabs: dict[str, GSTSlab] = {}
    for raw_cat, raw_rate in raw_slabs.items():
        cat = _read_str(raw_cat, section, str(raw_cat), "category")
        if cat in slabs:
            raise ConfigValidationError(
                f"{_format_ctx(section, cat)}: duplicate category {cat!r}."
            )
        rate = _read_percent(raw_rate, section, cat, "rate_percent", allow_zero=True)
        slabs[cat] = GSTSlab(category=cat, rate_percent=rate)
    return slabs


def _parse_products(raw_products: Any) -> dict[str, Product]:
    """Parse the products list into Product models keyed by id."""
    section = "products"
    if not isinstance(raw_products, list):
        raise ConfigValidationError(f"section {section!r}: expected a list.")

    products: dict[str, Product] = {}
    for idx, entry in enumerate(raw_products):
        label = _item_label(entry, "id", idx)
        if not isinstance(entry, dict):
            raise ConfigValidationError(
                f"{_format_ctx(section, label)}: expected an object."
            )
        _check_keys(entry, _PRODUCT_KEYS, _PRODUCT_KEYS, section, label)
        prod_id = _read_str(entry["id"], section, label, "id")
        if prod_id in products:
            raise ConfigValidationError(
                f"{_format_ctx(section, prod_id, 'id')}: duplicate product id {prod_id!r}."
            )
        name = _read_str(entry["name"], section, prod_id, "name")
        category = _read_str(entry["category"], section, prod_id, "category")
        unit_price = _read_decimal(
            entry["unit_price"], section, prod_id, "unit_price"
        )
        products[prod_id] = Product(
            id=prod_id,
            name=name,
            category=category,
            unit_price=unit_price,
        )
    return products


def _parse_discount_rules(raw_rules: Any) -> tuple[DiscountRule, ...]:
    """Parse the discount_rules list into DiscountRule models."""
    section = "discount_rules"
    if not isinstance(raw_rules, list):
        raise ConfigValidationError(f"section {section!r}: expected a list.")

    rules: list[DiscountRule] = []
    seen_ids: set[str] = set()
    for idx, entry in enumerate(raw_rules):
        label = _item_label(entry, "id", idx)
        if not isinstance(entry, dict):
            raise ConfigValidationError(
                f"{_format_ctx(section, label)}: expected an object."
            )
        _check_keys(entry, _RULE_REQUIRED_KEYS, _RULE_ALLOWED_KEYS, section, label)
        rule_id = _read_str(entry["id"], section, label, "id")
        if rule_id in seen_ids:
            raise ConfigValidationError(
                f"{_format_ctx(section, rule_id, 'id')}: duplicate rule id {rule_id!r}."
            )
        seen_ids.add(rule_id)

        name = _read_str(entry["name"], section, rule_id, "name")
        percent = _read_percent(entry["percent"], section, rule_id, "percent")
        categories = (
            _read_str_tuple(entry["categories"], section, rule_id, "categories")
            if "categories" in entry
            else ()
        )
        product_ids = (
            _read_str_tuple(entry["product_ids"], section, rule_id, "product_ids")
            if "product_ids" in entry
            else ()
        )
        if not categories and not product_ids:
            raise ConfigValidationError(
                f"{_format_ctx(section, rule_id)}: "
                "at least one of 'categories' or 'product_ids' must be non-empty."
            )
        priority = _read_int(entry["priority"], section, rule_id, "priority")
        exclusive = (
            _read_bool(entry["exclusive"], section, rule_id, "exclusive")
            if "exclusive" in entry
            else False
        )
        rules.append(
            DiscountRule(
                id=rule_id,
                name=name,
                percent=percent,
                categories=categories,
                product_ids=product_ids,
                priority=priority,
                exclusive=exclusive,
            )
        )
    return tuple(rules)


def _parse_coupons(raw_coupons: Any) -> dict[str, Coupon]:
    """Parse the coupons list into Coupon models keyed by uppercase code."""
    section = "coupons"
    if not isinstance(raw_coupons, list):
        raise ConfigValidationError(f"section {section!r}: expected a list.")

    coupons: dict[str, Coupon] = {}
    for idx, entry in enumerate(raw_coupons):
        label = _item_label(entry, "code", idx)
        if not isinstance(entry, dict):
            raise ConfigValidationError(
                f"{_format_ctx(section, label)}: expected an object."
            )
        _check_keys(entry, _COUPON_KEYS, _COUPON_KEYS, section, label)
        code = _read_str(entry["code"], section, label, "code").upper()
        if code in coupons:
            raise ConfigValidationError(
                f"{_format_ctx(section, code, 'code')}: duplicate coupon code {code!r}."
            )
        percent = _read_percent(entry["percent"], section, code, "percent")
        expiry_date = _read_date(entry["expiry_date"], section, code, "expiry_date")
        min_order_value = _read_decimal(
            entry["min_order_value"], section, code, "min_order_value"
        )
        coupons[code] = Coupon(
            code=code,
            percent=percent,
            expiry_date=expiry_date,
            min_order_value=min_order_value,
        )
    return coupons


def parse_config(data: dict[str, Any]) -> PricingConfig:
    """Parse a raw configuration dictionary into a :class:`PricingConfig`.

    Args:
        data: Top-level dictionary parsed from JSON configuration.

    Returns:
        A :class:`PricingConfig` containing parsed domain models.

    Raises:
        ConfigValidationError: If any section, field, type, or uniqueness
            constraint is violated.
    """
    if not isinstance(data, dict):
        raise ConfigValidationError(
            f"Top-level config must be a dict, got {type(data).__name__}."
        )

    missing_top = sorted(_TOP_LEVEL_KEYS - data.keys())
    if missing_top:
        raise ConfigValidationError(
            f"Missing required top-level section {missing_top[0]!r}."
        )
    unknown_top = sorted(data.keys() - _TOP_LEVEL_KEYS)
    if unknown_top:
        raise ConfigValidationError(
            f"Unknown top-level section {unknown_top[0]!r} is not allowed."
        )

    gst_slabs = _parse_gst_slabs(data["gst_slabs"])
    products = _parse_products(data["products"])
    discount_rules = _parse_discount_rules(data["discount_rules"])
    coupons = _parse_coupons(data["coupons"])

    return PricingConfig(
        products=products,
        gst_slabs=gst_slabs,
        discount_rules=discount_rules,
        coupons=coupons,
    )
