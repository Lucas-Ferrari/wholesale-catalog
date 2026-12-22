# Hand-written (tasks.md T006): data step 2 of 3 for brand text → factories
# (data-model.md § Migration, research.md §5).
#
# Uses historical models only and keeps its own copy of the name normalization, so later changes
# to catalog.models can't change what this migration does.

import unicodedata
from collections import Counter
from collections.abc import Iterable
from datetime import datetime

from django.db import migrations
from django.db.models import OuterRef, Subquery

EMPTY_BRAND_FACTORY = "Sin fábrica"


def _key(name: str) -> str:
    return unicodedata.normalize("NFKC", name.strip()).casefold()


def group_products(rows: Iterable[tuple[int, str, datetime]]) -> dict[str, tuple[str, list[int]]]:
    """Group `(id, brand, created_at)` rows by brand key.

    Returns `{key: (factory name, sorted product ids)}`. The name is the trimmed spelling used by
    the most products; on a tie, the spelling of the earliest product (by `created_at`, then
    `id`). Blank brands become "Sin fábrica" (merging with an existing brand of that name).
    """
    by_key: dict[str, list[tuple[datetime, int, str]]] = {}
    for pk, brand, created_at in rows:
        spelling = (brand or "").strip() or EMPTY_BRAND_FACTORY
        by_key.setdefault(_key(spelling), []).append((created_at, pk, spelling))

    groups: dict[str, tuple[str, list[int]]] = {}
    for key, members in by_key.items():
        members.sort()
        uses = Counter(spelling for _, _, spelling in members)
        top = max(uses.values())
        # members is in (created_at, id) order, so the first spelling with the top count wins ties.
        name = next(spelling for _, _, spelling in members if uses[spelling] == top)
        groups[key] = (name, sorted(pk for _, pk, _ in members))
    return groups


def forward(apps, schema_editor):
    Product = apps.get_model("catalog", "Product")
    Factory = apps.get_model("catalog", "Factory")

    rows = Product.objects.values_list("id", "brand", "created_at")
    for key, (name, ids) in group_products(rows).items():
        factory = Factory.objects.create(name=name, name_key=key)
        # update() leaves updated_at (auto_now) and every other column untouched.
        Product.objects.filter(pk__in=ids).update(factory=factory)

    missing = Product.objects.filter(factory__isnull=True).count()
    if missing:
        raise RuntimeError(f"{missing} producto(s) quedaron sin fábrica; la migración se revierte.")


def reverse(apps, schema_editor):
    Product = apps.get_model("catalog", "Product")
    Factory = apps.get_model("catalog", "Factory")
    names = Factory.objects.filter(pk=OuterRef("factory_id")).values("name")[:1]
    Product.objects.update(brand=Subquery(names))


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0002_factory"),
    ]

    operations = [
        migrations.RunPython(forward, reverse),
    ]
