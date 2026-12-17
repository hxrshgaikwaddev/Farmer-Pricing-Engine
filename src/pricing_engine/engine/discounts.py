"""Product-level discount rule selection and compound calculation."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext

from pricing_engine.exceptions import InvalidCartError
from pricing_engine.models import DiscountRule, Product
from pricing_engine.money import round_money, to_decimal

__all__ = [
    "DiscountOutcome",
    "line_gross_amount",
    "select_applicable_rules",
    "apply_discounts",
    "discount_line",
]

_HUNDRED = Decimal("100")
_LOCAL_PRECISION = 50


@dataclass(frozen=True, slots=True)
class DiscountOutcome:
    """Result of applying product discount rules to a single cart line.

    Attributes:
        gross_amount: Unit price multiplied by quantity, rounded to paisa.
        applied_rule_ids: Ordered tuple of applied discount rule IDs.
        discount_amount: Total product discount rounded half-up to paisa.
        discounted_amount: ``gross_amount - discount_amount``.
    """

    gross_amount: Decimal
    applied_rule_ids: tuple[str, ...]
    discount_amount: Decimal
    discounted_amount: Decimal


def line_gross_amount(unit_price: Decimal, quantity: int) -> Decimal:
    """Compute the rounded gross amount for a cart line.

    Args:
        unit_price: Non-negative product unit price as a ``Decimal``.
        quantity: Positive integer quantity (> 0, not a ``bool``).

    Returns:
        ``unit_price * quantity`` rounded to 2 decimal places via
        :func:`round_money`.

    Raises:
        InvalidCartError: If ``quantity`` is not a positive integer.
    """
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
        raise InvalidCartError(
            f"CartLine.quantity must be a positive int (not bool), got {quantity!r}."
        )
    price = to_decimal(unit_price)
    return round_money(price * quantity)


def select_applicable_rules(
    product: Product,
    rules: Iterable[DiscountRule],
) -> tuple[DiscountRule, ...]:
    """Select and order applicable discount rules for a product.

    Matching rules are sorted by ``(priority, id.casefold(), id)`` ascending.
    If any matching rule is exclusive, only the first exclusive rule in that
    sorted order is returned; otherwise all matching rules are returned.

    Args:
        product: Target catalog product.
        rules: Candidate discount rules.

    Returns:
        Ordered tuple of rules to apply.
    """
    matching = [rule for rule in rules if rule.matches(product)]
    ordered = sorted(
        matching,
        key=lambda rule: (rule.priority, rule.id.casefold(), rule.id),
    )
    for rule in ordered:
        if rule.exclusive:
            return (rule,)
    return tuple(ordered)


def apply_discounts(
    gross_amount: Decimal,
    rules: Sequence[DiscountRule],
) -> tuple[Decimal, Decimal]:
    """Apply percentage discount rules to a gross amount by compounding.

    Rules are compounded sequentially in high-precision local decimal context
    without intermediate rounding. A single ``ROUND_HALF_UP`` paisa rounding
    is applied to the total discount at the end, ensuring
    ``discount_amount + discounted_amount == gross_amount``.

    Args:
        gross_amount: Non-negative gross line amount.
        rules: Ordered sequence of discount rules to compound.

    Returns:
        A tuple ``(discount_amount, discounted_amount)``.
    """
    gross = round_money(to_decimal(gross_amount))
    if not rules:
        return (Decimal("0.00"), gross)

    with localcontext() as ctx:
        ctx.prec = _LOCAL_PRECISION
        remaining = gross
        for rule in rules:
            remaining = remaining * (_HUNDRED - rule.percent) / _HUNDRED

    discount_amount = round_money(gross - remaining)
    discounted_amount = gross - discount_amount
    return (discount_amount, discounted_amount)


def discount_line(
    product: Product,
    quantity: int,
    rules: Iterable[DiscountRule],
) -> DiscountOutcome:
    """Calculate the full product discount outcome for one cart line.

    Args:
        product: Catalog product being purchased.
        quantity: Positive integer quantity.
        rules: Configured discount rules.

    Returns:
        A :class:`DiscountOutcome` with gross, applied rules, discount, and
        discounted amounts.
    """
    gross = line_gross_amount(product.unit_price, quantity)
    selected = select_applicable_rules(product, rules)
    discount_amount, discounted_amount = apply_discounts(gross, selected)
    return DiscountOutcome(
        gross_amount=gross,
        applied_rule_ids=tuple(rule.id for rule in selected),
        discount_amount=discount_amount,
        discounted_amount=discounted_amount,
    )
