"""
Derived prices are never persisted (constitution II): only the inputs of final_price are stored.
"""

import re

from django.apps import apps
from django.db import models

ALLOWED = {"catalog.Product.base_price", "links.LinkItem.discount_pct"}
PRICE_LIKE = re.compile(r"price|discount|amount|total|precio|importe|monto|descuento", re.IGNORECASE)


def test_only_price_inputs_are_stored():
    found = [
        f"{model._meta.label}.{field.name}"
        for app in ("catalog", "links", "importer")
        for model in apps.get_app_config(app).get_models()
        for field in model._meta.local_fields
        if isinstance(field, models.DecimalField | models.FloatField)  # noqa: TID251 - detector
        or PRICE_LIKE.search(field.name)
    ]
    assert set(found) == ALLOWED, (
        f"Unexpected price-like model fields: {sorted(set(found) - ALLOWED)}; "
        f"missing: {sorted(ALLOWED - set(found))}. Never store a derived price: remove the field "
        "(and its migration) and call catalog.pricing.final_price(product.base_price, "
        "item.discount_pct) on each request. A new non-price decimal field must be added to "
        "ALLOWED in this test with the Lead's approval."
    )
