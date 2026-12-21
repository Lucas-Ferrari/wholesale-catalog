"""
Properties of the only price function (constitution II, spec FR-008).

Bounds come from the model validators, so widening a bound there widens these tests too.
"""

from decimal import ROUND_HALF_UP, Decimal, localcontext

from django.core.validators import MaxValueValidator, MinValueValidator
from hypothesis import example, given
from hypothesis import strategies as st

from catalog.models import Product
from catalog.pricing import final_price
from links.models import LinkItem

FIX = "Fix catalog/pricing.py (the root cause); don't loosen this property or round elsewhere."


def _limit(model, field_name: str, validator_class) -> Decimal:
    validators = model._meta.get_field(field_name).validators
    (limit,) = [v.limit_value for v in validators if type(v) is validator_class]
    return Decimal(limit)


def _max_storable(model, field_name: str) -> Decimal:
    field = model._meta.get_field(field_name)
    return (Decimal(10) ** field.max_digits - 1).scaleb(-field.decimal_places)


BASE_PLACES = Product._meta.get_field("base_price").decimal_places
PCT_PLACES = LinkItem._meta.get_field("discount_pct").decimal_places

bases = st.decimals(
    min_value=_limit(Product, "base_price", MinValueValidator),
    max_value=_max_storable(Product, "base_price"),
    places=BASE_PLACES,
)
discounts = st.decimals(
    min_value=_limit(LinkItem, "discount_pct", MinValueValidator),
    max_value=_limit(LinkItem, "discount_pct", MaxValueValidator),
    places=PCT_PLACES,
)


def oracle(base: Decimal, discount_pct: Decimal) -> Decimal:
    """Written differently from production: subtract the discount amount, then round once."""
    with localcontext() as ctx:
        ctx.prec = 60
        exact = base - (base * discount_pct).scaleb(-2)
        return exact.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@given(base=bases, discount_pct=discounts)
def test_result_is_a_two_decimal_decimal_between_zero_and_base(base, discount_pct):
    result = final_price(base, discount_pct)
    assert type(result) is Decimal, f"final_price returned {type(result).__name__}. {FIX}"
    assert result.as_tuple().exponent == -2, f"{result} does not have exactly 2 decimals. {FIX}"
    assert Decimal("0") <= result <= base, f"{result} is outside 0..{base}. {FIX}"


@given(base=bases)
def test_zero_discount_is_the_base_price(base):
    result = final_price(base, Decimal("0"))
    assert result == base.quantize(Decimal("0.01")), f"0% changed {base} into {result}. {FIX}"
    assert result.as_tuple().exponent == -2, f"{result} does not have exactly 2 decimals. {FIX}"


# Exact half-centavo ties, where half-up differs from Python's default half-even.
@example(base=Decimal("0.01"), discount_pct=Decimal("50"))
@example(base=Decimal("0.05"), discount_pct=Decimal("50"))
@example(base=Decimal("48237.45"), discount_pct=Decimal("10"))
@given(base=bases, discount_pct=discounts)
def test_matches_round_half_up_oracle(base, discount_pct):
    expected = oracle(base, discount_pct)
    result = final_price(base, discount_pct)
    assert result == expected, (
        f"final_price({base}, {discount_pct}) = {result}, expected {expected} (round half up). {FIX}"
    )


@given(half_cents=st.integers(min_value=0, max_value=10**9))
def test_ties_round_up(half_cents):
    """An odd number of centavos at 50% is always an exact tie."""
    base = Decimal(2 * half_cents + 1).scaleb(-2)
    expected = Decimal(half_cents + 1).scaleb(-2)
    result = final_price(base, Decimal("50"))
    assert result == expected, f"tie at {base} × 50% gave {result}, expected {expected}. {FIX}"
