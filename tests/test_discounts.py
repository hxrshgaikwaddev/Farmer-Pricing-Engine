"""Unit tests for pricing_engine.engine.discounts."""

from decimal import Decimal

import pytest

from pricing_engine.engine.discounts import (
    apply_discounts,
    discount_line,
    line_gross_amount,
)
from pricing_engine.exceptions import InvalidCartError
from pricing_engine.models import DiscountRule, Product


def _make_product(
    pid: str = "P1",
    category: str = "seeds",
    price: str = "100.00",
) -> Product:
    """Create a sample Product for discount tests."""
    return Product(
        id=pid,
        name=f"Product {pid}",
        category=category,
        unit_price=Decimal(price),
    )


def _make_rule(
    rid: str,
    percent: str,
    *,
    categories: tuple[str, ...] = ("seeds",),
    product_ids: tuple[str, ...] = (),
    priority: int = 10,
    exclusive: bool = False,
) -> DiscountRule:
    """Create a sample DiscountRule for discount tests."""
    return DiscountRule(
        id=rid,
        name=f"Rule {rid}",
        percent=Decimal(percent),
        categories=categories,
        product_ids=product_ids,
        priority=priority,
        exclusive=exclusive,
    )


def test_no_matching_rule_gives_zero_discount() -> None:
    """When no rule matches, discount is 0.00 and discounted equals gross."""
    product = _make_product(category="seeds", price="500.00")
    other_rule = _make_rule("R1", "10", categories=("fertilizer",))

    outcome = discount_line(product, 3, [other_rule])

    assert outcome.gross_amount == Decimal("1500.00")
    assert outcome.applied_rule_ids == ()
    assert outcome.discount_amount == Decimal("0.00")
    assert outcome.discounted_amount == Decimal("1500.00")


def test_single_rule_matches_by_category_and_by_product_id() -> None:
    """Single matching rule applies whether matched by category or product_id."""
    prod = _make_product(pid="SEED-1", category="seeds", price="200.00")
    cat_rule = _make_rule("CAT10", "10", categories=("seeds",))
    id_rule = _make_rule("ID5", "5", categories=(), product_ids=("SEED-1",))

    out_cat = discount_line(prod, 2, [cat_rule])
    assert out_cat.applied_rule_ids == ("CAT10",)
    assert out_cat.discount_amount == Decimal("40.00")
    assert out_cat.discounted_amount == Decimal("360.00")

    out_id = discount_line(prod, 2, [id_rule])
    assert out_id.applied_rule_ids == ("ID5",)
    assert out_id.discount_amount == Decimal("20.00")
    assert out_id.discounted_amount == Decimal("380.00")


def test_stacked_rules_compound_not_add() -> None:
    """Stacked rules compound: 22000 with 10% then 5% gives 18810.00, not 18700.00."""
    prod = _make_product(price="2200.00")
    r1 = _make_rule("R10", "10", priority=10)
    r2 = _make_rule("R5", "5", priority=20)

    outcome = discount_line(prod, 10, [r2, r1])

    assert outcome.gross_amount == Decimal("22000.00")
    assert outcome.applied_rule_ids == ("R10", "R5")
    assert outcome.discount_amount == Decimal("3190.00")
    assert outcome.discounted_amount == Decimal("18810.00")


def test_rule_ordering_by_priority_then_id() -> None:
    """Application order follows priority ascending, with ties broken by rule id."""
    prod = _make_product(price="100.00")
    r_b = _make_rule("B-RULE", "10", priority=10)
    r_a = _make_rule("A-RULE", "10", priority=10)
    r_first = _make_rule("Z-FIRST", "5", priority=5)

    outcome = discount_line(prod, 1, [r_b, r_a, r_first])

    assert outcome.applied_rule_ids == ("Z-FIRST", "A-RULE", "B-RULE")


def test_exclusive_rule_applies_alone_over_lower_priority_non_exclusive() -> None:
    """Exclusive rule applies alone even if a non-exclusive rule has lower priority."""
    prod = _make_product(price="1000.00")
    non_excl = _make_rule("A", "10", priority=10, exclusive=False)
    excl = _make_rule("B", "20", priority=50, exclusive=True)

    outcome = discount_line(prod, 1, [non_excl, excl])

    assert outcome.applied_rule_ids == ("B",)
    assert outcome.discount_amount == Decimal("200.00")
    assert outcome.discounted_amount == Decimal("800.00")


def test_two_exclusive_rules_only_first_by_priority_applies() -> None:
    """When multiple exclusive rules match, only the first by priority applies."""
    prod = _make_product(price="1000.00")
    excl_1 = _make_rule("E1", "15", priority=5, exclusive=True)
    excl_2 = _make_rule("E2", "30", priority=20, exclusive=True)

    outcome = discount_line(prod, 1, [excl_2, excl_1])

    assert outcome.applied_rule_ids == ("E1",)
    assert outcome.discount_amount == Decimal("150.00")
    assert outcome.discounted_amount == Decimal("850.00")


def test_hundred_percent_discount_gives_zero_discounted() -> None:
    """100% discount results in 0.00 discounted amount."""
    prod = _make_product(price="250.00")
    free_rule = _make_rule("FREE", "100", priority=1)

    outcome = discount_line(prod, 2, [free_rule])

    assert outcome.discount_amount == Decimal("500.00")
    assert outcome.discounted_amount == Decimal("0.00")


def test_half_paisa_rounding_on_discount() -> None:
    """Gross 12.50 with 5% (0.625) rounds half-up to discount 0.63 and discounted 11.87."""
    prod = _make_product(price="12.50")
    rule = _make_rule("R5", "5", priority=1)

    outcome = discount_line(prod, 1, [rule])

    assert outcome.discount_amount == Decimal("0.63")
    assert outcome.discounted_amount == Decimal("11.87")


@pytest.mark.parametrize(
    ("gross", "percents"),
    [
        ("100.00", ["10"]),
        ("12.50", ["5"]),
        ("999.99", ["7.5", "3.25"]),
        ("22000.00", ["10", "5"]),
        ("1.01", ["33.33", "12.5"]),
    ],
)
def test_discount_plus_discounted_always_equals_gross(
    gross: str,
    percents: list[str],
) -> None:
    """discount_amount + discounted_amount always equals gross_amount."""
    rules = [_make_rule(f"R{i}", p, priority=i) for i, p in enumerate(percents)]
    gross_dec = Decimal(gross)

    discount_amt, discounted_amt = apply_discounts(gross_dec, rules)

    assert discount_amt + discounted_amt == gross_dec
    assert isinstance(discount_amt, Decimal)
    assert isinstance(discounted_amt, Decimal)


def test_very_large_value_uses_decimal_without_precision_loss() -> None:
    """Large 650000 x 100 units with 3% computes exact Decimal results."""
    prod = _make_product(price="650000.00")
    rule = _make_rule("BIG3", "3", priority=1)

    outcome = discount_line(prod, 100, [rule])

    assert outcome.gross_amount == Decimal("65000000.00")
    assert outcome.discount_amount == Decimal("1950000.00")
    assert outcome.discounted_amount == Decimal("63050000.00")
    assert isinstance(outcome.discounted_amount, Decimal)


@pytest.mark.parametrize("bad_qty", [0, -1, 2.5, True])
def test_line_gross_amount_rejects_invalid_quantity(bad_qty: object) -> None:
    """line_gross_amount rejects 0, negative, float, and bool quantities."""
    with pytest.raises(InvalidCartError):
        line_gross_amount(Decimal("100.00"), bad_qty)  # type: ignore[arg-type]


def test_input_rules_not_mutated_and_results_contain_no_float() -> None:
    """Input rule list order is preserved and all result amounts are Decimal."""
    prod = _make_product(price="500.00")
    r_high = _make_rule("HIGH", "5", priority=30)
    r_low = _make_rule("LOW", "10", priority=10)
    rules = [r_high, r_low]

    outcome = discount_line(prod, 2, rules)

    assert rules == [r_high, r_low]
    assert not isinstance(outcome.gross_amount, float)
    assert not isinstance(outcome.discount_amount, float)
    assert not isinstance(outcome.discounted_amount, float)
