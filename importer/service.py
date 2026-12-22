"""
parse -> stage -> (preview) -> apply. `apply_batch` is the only writer of catalog data (constitution VI).
"""

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone

from catalog.models import Factory, Product, ProductImage

from .models import ImportBatch
from .parsers import parse_pdf
from .planning import NEW, SKIPPED, UPDATE, Item, Plan, build_plan
from .staging import StagedRow


class StalePreview(Exception):
    """The batch or the catalog changed after the preview was shown."""


def stage(uploads: list[tuple[str, bytes]], factory_name: str) -> ImportBatch:
    """Parse every file before writing anything, so one bad file stages nothing."""
    results = [(name, parse_pdf(data, name)) for name, data in uploads]
    batch = ImportBatch.objects.create(factory_name=factory_name)
    stored: dict[str, str] = {}
    rows, warnings, files = [], [], []
    for name, result in results:
        for key, data in result.photos.items():
            if key not in stored:
                stored[key] = default_storage.save(f"imports/{batch.pk}/{key}.jpg", ContentFile(data))
        for row in result.rows:
            row.photos = [stored[key] for key in row.photos]
            rows.append(row.to_json())
        warnings += result.warnings
        files.append({"name": name, "kind": result.kind, "rows": len(result.rows), "photos": len(result.photos)})
    batch.rows, batch.warnings, batch.files = rows, warnings, files
    batch.save(update_fields=["rows", "warnings", "files"])
    return batch


def plan_for(batch: ImportBatch) -> Plan:
    return build_plan([StagedRow.from_json(row) for row in batch.rows], batch.factory_name, batch.assignments)


def assign_codes(batch: ImportBatch, chosen: dict[str, str]) -> bool:
    """Keep the administrator's choices for photo codes. True if they change what the preview showed."""
    current = {a.key: a.target for a in plan_for(batch).assignments}
    changes = {key: target for key, target in chosen.items() if key in current and target != current[key]}
    if not changes:
        return False
    assignments = {**batch.assignments, **changes}
    staged = ImportBatch.objects.filter(pk=batch.pk, status=ImportBatch.Status.STAGED)
    if not staged.update(assignments=assignments):
        raise StalePreview("Esta importación ya fue aplicada o descartada.")
    batch.assignments = assignments
    return True


def staged_photos(batch: ImportBatch) -> set[str]:
    return {path for row in batch.rows for path in row["photos"]}


def _delete_staged_photos(batch: ImportBatch) -> None:
    for path in staged_photos(batch):
        if default_storage.exists(path):
            default_storage.delete(path)


def _claim(batch: ImportBatch, status: str) -> None:
    claimed = ImportBatch.objects.filter(pk=batch.pk, status=ImportBatch.Status.STAGED).update(status=status)
    if not claimed:
        raise StalePreview("Esta importación ya fue aplicada o descartada.")
    batch.status = status


def discard(batch: ImportBatch) -> None:
    with transaction.atomic():
        _claim(batch, ImportBatch.Status.DISCARDED)
    _delete_staged_photos(batch)


def _add_photos(product: Product, item: Item) -> int:
    added = 0
    for path in item.photos:
        if not default_storage.exists(path):
            continue
        with default_storage.open(path) as handle:
            content = ContentFile(handle.read(), name=path.rsplit("/", 1)[-1])
        image = ProductImage(product=product, original=content, position=added)
        image.full_clean()  # same rules as a manual upload: type, size, maximum per product
        image.save()
        added += 1
    return added


def _create_factory(name: str) -> Factory:
    factory = Factory(name=name)
    factory.full_clean()
    factory.save()
    return factory


def _create(batch: ImportBatch, factory: Factory, item: Item, pause: bool) -> Product:
    assert item.price is not None  # noqa: S101 - planning never marks a priceless item as new
    product = Product(
        name=item.code,
        sku=item.code,
        factory=factory,
        category=item.line,
        base_price=item.price,
        currency=batch.currency,
        colors=item.colors,
        size_curve=item.size_curve,
        status=Product.Status.PAUSED if pause and item.pause else Product.Status.ACTIVE,
    )
    product.full_clean()
    product.save()
    return product


def _update(item: Item, pause: bool) -> Product:
    assert item.product_id is not None  # noqa: S101 - only existing products are updated
    product = Product.objects.get(pk=item.product_id)
    if item.price is not None:
        product.base_price = item.price
    product.sku = product.sku or item.code
    product.colors = item.colors or product.colors
    product.size_curve = item.size_curve or product.size_curve
    product.category = product.category or item.line
    if pause and item.pause and Product.can_transition(product.status, Product.Status.PAUSED):
        product.status = Product.Status.PAUSED
    product.save()
    return product


@transaction.atomic
def apply_batch(batch: ImportBatch, pause: bool, fingerprint: str) -> dict[str, int]:
    _claim(batch, ImportBatch.Status.APPLIED)
    plan = plan_for(batch)
    if plan.fingerprint() != fingerprint:
        raise StalePreview("El catálogo cambió desde la vista previa. Revisala y confirmá de nuevo.")
    summary = {"new": 0, "updated": 0, "price_changes": 0, "paused": 0, "photos": 0, "skipped": 0}
    factory = plan.factory
    for item in plan.items:
        if item.action == NEW:
            factory = factory or _create_factory(batch.factory_name)
            product = _create(batch, factory, item, pause)
            summary["new"] += 1
        elif item.action == UPDATE:
            if item.changes == ["pausar"] and not pause:
                continue
            product = _update(item, pause)
            summary["updated"] += 1
        else:
            summary["skipped"] += item.action == SKIPPED
            continue
        summary["paused"] += pause and item.pause
        summary["photos"] += _add_photos(product, item)
    summary["price_changes"] = len(plan.price_changes)
    batch.summary, batch.applied_at = summary, timezone.now()
    batch.save(update_fields=["summary", "applied_at"])
    transaction.on_commit(lambda: _delete_staged_photos(batch))
    return summary
