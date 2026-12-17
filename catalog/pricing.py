"""
The ONLY place prices are computed (constitution II, research.md §9).

Discounted prices are never stored: every view calls `final_price` with the product's current
base price and the link's stored discount, so base price changes propagate immediately (FR-008).
"""

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
HUNDRED = Decimal("100")


def _as_decimal(value: Decimal | int | str, name: str) -> Decimal:
    if isinstance(value, float):
        raise TypeError(f"{name} must not be a float; use Decimal for money")
    return value if isinstance(value, Decimal) else Decimal(value)


def final_price(base: Decimal, discount_pct: Decimal) -> Decimal:
    """base × (100 − discount) / 100, rounded half up to centavos."""
    base = _as_decimal(base, "base")
    discount_pct = _as_decimal(discount_pct, "discount_pct")
    return (base * (HUNDRED - discount_pct) / HUNDRED).quantize(CENT, rounding=ROUND_HALF_UP)
