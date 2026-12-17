"""Brand text → factories migration (data-model.md § Migration; research.md §5).

Self-contained: rows are created through the historical models of the migration state, never
through the conftest fixtures (those use the current models).
"""

import importlib
from datetime import datetime, timedelta
from datetime import timezone as dt_timezone
from decimal import Decimal

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("catalog", "0001_initial")]
AFTER = [("catalog", "0004_product_factory_required")]

backfill = importlib.import_module("catalog.migrations.0003_backfill_factories")

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=dt_timezone.utc)


def _migrate(targets):
    """Migrate to `targets` and return the historical apps of everything now applied."""
    MigrationExecutor(connection).migrate(targets)
    loader = MigrationExecutor(connection).loader
    return loader.project_state(list(loader.applied_migrations)).apps


@pytest.fixture
def migrator(request):
    """Yields a `migrate(targets) -> historical apps` helper; restores the latest schema afterwards."""

    def _finish():
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    request.addfinalizer(_finish)
    return _migrate


@pytest.fixture
def old_data(migrator):
    """Products as they existed in 001 (brand text), plus an image, a link and link items."""
    apps = migrator(BEFORE)
    Product = apps.get_model("catalog", "Product")
    ProductImage = apps.get_model("catalog", "ProductImage")
    ClientLink = apps.get_model("links", "ClientLink")
    LinkItem = apps.get_model("links", "LinkItem")

    # (brand, status, minutes after T0). "Pampa" gets the lower id but the later created_at, so
    # the tie must be broken by created_at before id.
    rows = [
        ("Calzados Sur", "active", 1),
        ("calzados sur", "paused", 2),
        ("Calzados Sur ", "deleted", 3),
        ("Pampa", "active", 5),
        (" pampa", "paused", 4),
        ("   ", "active", 6),
    ]
    products = []
    for index, (brand, status, minutes) in enumerate(rows):
        product = Product.objects.create(
            name=f"Modelo {index}", brand=brand, base_price=Decimal(f"{1000 + index}.50"), status=status
        )
        Product.objects.filter(pk=product.pk).update(
            created_at=T0 + timedelta(minutes=minutes),
            updated_at=T0 + timedelta(days=1, minutes=minutes),
        )
        products.append(product)

    ProductImage.objects.create(product=products[0], original="originals/a.jpg", position=0)
    link = ClientLink.objects.create(client_label="Zapatería Núñez")
    LinkItem.objects.create(link=link, product=products[0], discount_pct=Decimal("15"), position=0)
    LinkItem.objects.create(link=link, product=products[3], discount_pct=Decimal("0"), position=1)

    snapshot = {
        p.pk: (p.base_price, p.status, p.updated_at)
        for p in Product.objects.all()
    }
    counts = _counts(apps)
    return {"ids": [p.pk for p in products], "snapshot": snapshot, "counts": counts}


def _counts(apps) -> dict[str, int]:
    return {
        model: apps.get_model(app, model).objects.count()
        for app, model in [
            ("catalog", "Product"),
            ("catalog", "ProductImage"),
            ("links", "ClientLink"),
            ("links", "LinkItem"),
        ]
    }


@pytest.mark.django_db(transaction=True)
def test_forward_creates_one_factory_per_brand_key(old_data, migrator):
    apps = migrator(AFTER)
    Factory = apps.get_model("catalog", "Factory")
    Product = apps.get_model("catalog", "Product")
    ids = old_data["ids"]

    assert sorted(Factory.objects.values_list("name", flat=True)) == ["Calzados Sur", "Sin fábrica", "pampa"]
    assert sorted(Factory.objects.values_list("name_key", flat=True)) == ["calzados sur", "pampa", "sin fábrica"]
    assert Factory.objects.filter(contact="", notes="").count() == 3

    factory_of = dict(Product.objects.values_list("pk", "factory__name"))
    assert [factory_of[pk] for pk in ids] == [
        "Calzados Sur",
        "Calzados Sur",
        "Calzados Sur",
        "pampa",
        "pampa",
        "Sin fábrica",
    ]
    assert not Product.objects.filter(factory__isnull=True).exists()


@pytest.mark.django_db(transaction=True)
def test_forward_keeps_counts_prices_statuses_and_timestamps(old_data, migrator):
    apps = migrator(AFTER)
    Product = apps.get_model("catalog", "Product")

    assert _counts(apps) == old_data["counts"]
    after = {p.pk: (p.base_price, p.status, p.updated_at) for p in Product.objects.all()}
    assert after == old_data["snapshot"]


@pytest.mark.django_db(transaction=True)
def test_reverse_on_non_empty_table_restores_brand_from_factory_names(old_data, migrator):
    migrator(AFTER)
    apps = migrator(BEFORE)
    Product = apps.get_model("catalog", "Product")
    ids = old_data["ids"]

    brand_of = dict(Product.objects.values_list("pk", "brand"))
    assert [brand_of[pk] for pk in ids] == [
        "Calzados Sur",
        "Calzados Sur",
        "Calzados Sur",
        "pampa",
        "pampa",
        "Sin fábrica",
    ]
    assert _counts(apps) == old_data["counts"]


@pytest.mark.django_db(transaction=True)
def test_forward_on_empty_table_creates_no_factory(migrator):
    migrator(BEFORE)
    apps = migrator(AFTER)
    assert not apps.get_model("catalog", "Factory").objects.exists()


# --- Pure grouping function -----------------------------------------------------------------


class TestGroupProducts:
    def test_most_used_spelling_wins(self):
        rows = [
            (1, "calzados sur", T0),
            (2, "Calzados Sur", T0 + timedelta(minutes=1)),
            (3, "Calzados Sur ", T0 + timedelta(minutes=2)),
        ]
        assert backfill.group_products(rows) == {"calzados sur": ("Calzados Sur", [1, 2, 3])}

    def test_tie_goes_to_earliest_created_product(self):
        rows = [(1, "Pampa", T0 + timedelta(minutes=5)), (2, " pampa", T0)]
        assert backfill.group_products(rows) == {"pampa": ("pampa", [1, 2])}

    def test_tie_on_created_at_goes_to_lowest_id(self):
        rows = [(7, "PAMPA", T0), (3, "Pampa", T0)]
        assert backfill.group_products(rows) == {"pampa": ("Pampa", [3, 7])}

    def test_blank_brand_goes_to_sin_fabrica_and_merges_with_existing(self):
        rows = [(1, "   ", T0), (2, "", T0), (3, "Sin Fábrica", T0 + timedelta(minutes=1))]
        assert backfill.group_products(rows) == {"sin fábrica": ("Sin fábrica", [1, 2, 3])}

    def test_unicode_variants_share_one_group(self):
        rows = [(1, "ÑANDÚ", T0), (2, "ñandú ", T0 + timedelta(minutes=1)), (3, "Ñandú", T0)]
        groups = backfill.group_products(rows)
        assert list(groups) == ["ñandú"]
        assert groups["ñandú"][1] == [1, 2, 3]
