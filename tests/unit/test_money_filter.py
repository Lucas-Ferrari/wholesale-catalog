from decimal import Decimal

import pytest

from catalog.templatetags.money import ars, discount_label


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("48237.51"), "$ 48.237,51"),
        (Decimal("0"), "$ 0,00"),
        (Decimal("1000000"), "$ 1.000.000,00"),
        (Decimal("999.5"), "$ 999,50"),
        (Decimal("12.345"), "$ 12,35"),  # half up
    ],
)
def test_ars(value, expected):
    assert ars(value) == expected


def test_ars_empty_values():
    assert ars(None) == ""
    assert ars("") == ""


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("12.50"), "-12.5%"),
        (Decimal("15.00"), "-15%"),
        (Decimal("12.75"), "-12.75%"),
        (Decimal("60"), "-60%"),
        (Decimal("10"), "-10%"),
    ],
)
def test_discount_label(value, expected):
    assert discount_label(value) == expected
