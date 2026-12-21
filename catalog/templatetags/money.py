"""
Price display filters (research.md §9). Deliberately independent from Django's locale
formatting so the output is deterministic and easy to test.
"""

from decimal import ROUND_HALF_UP, Decimal

from django import template

from catalog.pricing import CENT

register = template.Library()


@register.filter
def ars(value) -> str:
    """Decimal("48237.51") → "$ 48.237,51" (dot for thousands, comma for decimals)."""
    if value is None or value == "":
        return ""
    amount = Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)
    sign = "-" if amount < 0 else ""
    integer_part, decimal_part = f"{abs(amount):.2f}".split(".")
    grouped = f"{int(integer_part):,}".replace(",", ".")
    return f"{sign}$ {grouped},{decimal_part}"


@register.filter
def discount_label(value) -> str:
    """Decimal("12.50") → "-12.5%", Decimal("15.00") → "-15%"."""
    if value is None or value == "":
        return ""
    normalized = Decimal(str(value)).normalize()
    return f"-{normalized:f}%"
