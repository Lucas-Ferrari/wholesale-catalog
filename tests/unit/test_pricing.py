from decimal import Decimal

import pytest

from catalog.pricing import final_price


@pytest.mark.parametrize(
    ("base", "discount", "expected"),
    [
        ("48237.50", "0", "48237.50"),  # no discount → base price
        ("48237.50", "15", "41001.88"),  # 41001.875 → half up
        ("100.00", "60", "40.00"),  # upper boundary
        ("1000.00", "12.75", "872.50"),  # 2-decimal discount
        ("0.01", "50", "0.01"),  # 0.005 → half up to 0.01
        ("10.00", "12.5", "8.75"),
        ("19999.99", "33.33", "13333.99"),  # 13333.993333 → 13333.99
    ],
)
def test_final_price(base, discount, expected):
    assert final_price(Decimal(base), Decimal(discount)) == Decimal(expected)


def test_final_price_has_exactly_two_decimals():
    result = final_price(Decimal("100"), Decimal("0"))
    assert isinstance(result, Decimal)
    assert result.as_tuple().exponent == -2


def test_final_price_rejects_floats():
    with pytest.raises(TypeError):
        final_price(100.0, Decimal("10"))  # type: ignore[arg-type]  # on purpose
    with pytest.raises(TypeError):
        final_price(Decimal("100"), 10.0)  # type: ignore[arg-type]  # on purpose
