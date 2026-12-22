"""
Staged rows + the current catalog -> what confirming would do. Read only: used by the preview and by apply.
"""

import hashlib
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import cast

from django.db.models import CharField

from catalog.models import MAX_IMAGES_PER_PRODUCT, Product

from .codes import match_key
from .staging import PHOTO_CATALOG, PRICE_LIST, StagedRow

LIST = "list"
FINAL = "final"
BASIS_CHOICES = [(LIST, "Precio de lista (columna PRECIO)"), (FINAL, "Precio final (con el descuento de la lista)")]

NEW = "new"
UPDATE = "update"
UNCHANGED = "unchanged"
SKIPPED = "skipped"


@dataclass
class Item:
    key: str
    code: str
    rows: list[StagedRow]
    action: str = UNCHANGED
    product_id: int | None = None
    line: str = ""
    colors: str = ""
    sold_out_colors: str = ""
    size_curve: str = ""
    price: Decimal | None = None  # the value that would become base_price
    old_price: Decimal | None = None
    pause: bool = False  # proposed: every row is sold out
    changes: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    photos: list[str] = field(default_factory=list)  # to be attached
    photo_count: int = 0  # after applying

    @property
    def cover(self) -> str:
        """File name of the first staged photo, for the preview thumbnail."""
        return self.photos[0].rsplit("/", 1)[-1] if self.photos else ""

    # Every value the files gave, so a conflict is visible in the preview.
    @property
    def list_prices(self) -> list[Decimal]:
        return list(dict.fromkeys(r.list_price for r in self.rows if r.list_price is not None))

    @property
    def discounts(self) -> list[Decimal]:
        return list(dict.fromkeys(r.discount_pct for r in self.rows if r.discount_pct is not None))

    @property
    def final_amounts(self) -> list[Decimal]:
        return list(dict.fromkeys(r.final_amount for r in self.rows if r.final_amount is not None))

    @property
    def price_changed(self) -> bool:
        return self.action == UPDATE and self.price is not None and self.price != self.old_price


@dataclass
class Plan:
    basis: str
    items: list[Item] = field(default_factory=list)
    missing: list[Product] = field(default_factory=list)
    photos_without_price: list[str] = field(default_factory=list)

    def by_action(self, action: str) -> list[Item]:
        return [item for item in self.items if item.action == action]

    @property
    def new(self) -> list[Item]:
        return self.by_action(NEW)

    @property
    def updates(self) -> list[Item]:
        return self.by_action(UPDATE)

    @property
    def unchanged(self) -> list[Item]:
        return self.by_action(UNCHANGED)

    @property
    def skipped(self) -> list[Item]:
        return self.by_action(SKIPPED)

    @property
    def price_changes(self) -> list[Item]:
        return [item for item in self.items if item.price_changed]

    @property
    def to_pause(self) -> list[Item]:
        return [item for item in self.items if item.pause]

    @property
    def flagged(self) -> list[Item]:
        return [item for item in self.items if item.flags]

    @property
    def without_photo(self) -> list[Item]:
        return [item for item in self.items if item.action != SKIPPED and not item.photo_count]

    def fingerprint(self) -> str:
        state = [
            [i.key, i.action, i.product_id, str(i.price), str(i.old_price), i.pause, i.colors, i.size_curve, i.photos]
            for i in self.items
        ]
        return hashlib.sha256(json.dumps([self.basis, state]).encode()).hexdigest()


def _distinct(values: Iterable[str]) -> list[str]:
    """Unique non-empty values ignoring case and spacing, in order of appearance."""
    seen: dict[str, str] = {}
    for value in values:
        if value:
            seen.setdefault(" ".join(value.upper().split()), value)
    return list(seen.values())


def _curve_key(curve: str) -> str:
    return re.sub(r"\s+", " ", curve.upper().replace("-", "/")).strip()


def _fit(model_field: str, value: str, item: Item) -> str:
    limit = cast(CharField, Product._meta.get_field(model_field)).max_length
    assert limit  # noqa: S101 - every field passed here has a max_length
    if len(value) > limit:
        item.flags.append(f"«{model_field}» es demasiado largo y se recortó.")
    return value[:limit]


def build_plan(rows: list[StagedRow], brand: str, basis: str) -> Plan:
    plan = Plan(basis)
    listed: dict[str, list[StagedRow]] = {}
    catalog_photos: dict[str, list[str]] = {}
    catalog_codes: dict[str, str] = {}
    for row in rows:
        key = match_key(row.code)
        if row.kind == PRICE_LIST:
            listed.setdefault(key, []).append(row)
        elif row.kind == PHOTO_CATALOG:
            catalog_codes.setdefault(key, row.code)
            catalog_photos.setdefault(key, []).extend(row.photos)

    existing: dict[str, list[Product]] = {}
    for product in Product.objects.filter(brand__iexact=brand).prefetch_related("images"):
        if product.sku:
            existing.setdefault(match_key(product.sku), []).append(product)

    for key, group in listed.items():
        item = _price_item(key, group, existing.get(key, []), basis)
        row_photos = [photo for row in sorted(group, key=lambda r: r.sold_out) for photo in row.photos]
        _plan_photos(item, catalog_photos.get(key) or row_photos, existing.get(key, []))
        plan.items.append(item)

    # Catalog photos for products already loaded in an earlier import.
    for key, code in catalog_codes.items():
        if key in listed:
            continue
        matches = existing.get(key, [])
        if len(matches) != 1 or matches[0].status == Product.Status.DELETED:
            plan.photos_without_price.append(code)
            continue
        product = matches[0]
        item = Item(key, product.sku, [], product_id=product.pk, line=product.category, price=product.base_price)
        item.old_price = product.base_price
        _plan_photos(item, catalog_photos[key], matches)
        item.action = UPDATE if item.photos else UNCHANGED
        plan.items.append(item)

    lines = {row.line.casefold() for group in listed.values() for row in group if row.line}
    for key, products in existing.items():
        if key not in listed:
            plan.missing += [
                p for p in products if p.status != Product.Status.DELETED and p.category.casefold() in lines
            ]
    return plan


def _price_item(key: str, rows: list[StagedRow], matches: list[Product], basis: str) -> Item:
    item = Item(key, rows[0].code, rows)
    available = [row for row in rows if not row.sold_out]
    item.pause = not available
    item.colors = ", ".join(_distinct(row.color for row in (available or rows)))
    in_stock = {color.upper() for color in _distinct(row.color for row in available)}
    sold_out = [c for c in _distinct(row.color for row in rows if row.sold_out) if c.upper() not in in_stock]
    item.sold_out_colors = ", ".join(sold_out)
    item.line = next((row.line for row in rows if row.line), "")

    for row in rows:
        item.flags += [f"{problem} (pág. {row.page}, {row.color})" for problem in row.problems]

    curves = {_curve_key(row.size_curve): row.size_curve for row in rows if row.size_curve}
    if len(curves) > 1:
        item.flags.append("Curvas de talles distintas para el mismo código: " + " / ".join(curves.values()))
    else:
        item.size_curve = next(iter(curves.values()), "")

    prices = {row.list_price if basis == LIST else row.final_amount for row in rows}
    price_conflict = len(prices) > 1 or None in prices
    for label, values in (
        ("Precios de lista", {row.list_price for row in rows}),
        ("Descuentos", {row.discount_pct for row in rows}),
        ("Precios finales", {row.final_amount for row in rows}),
    ):
        if len(values - {None}) > 1:
            item.flags.append(f"{label} distintos para el mismo código.")
    if not price_conflict:
        item.price = next(iter(prices))

    item.colors = _fit("colors", item.colors, item)
    item.size_curve = _fit("size_curve", item.size_curve, item)
    item.line = _fit("category", item.line, item)

    if len(matches) > 1:
        item.action = SKIPPED
        item.flags.append("Hay más de un producto con este código en el catálogo; no se toca ninguno.")
    elif not matches:
        item.code = _fit("sku", item.code, item)
        if price_conflict:
            item.action = SKIPPED
            item.flags.append("No se crea: no se puede saber el precio.")
        else:
            item.action = NEW
    else:
        _plan_update(item, matches[0])
    return item


def _plan_update(item: Item, product: Product) -> None:
    item.product_id = product.pk
    item.code = product.sku
    item.old_price = product.base_price
    if product.status == Product.Status.DELETED:
        item.action, item.pause = SKIPPED, False
        item.flags.append("El producto está eliminado; no se modifica ni se restaura.")
        return
    if item.price is None:
        item.flags.append("El precio no se actualiza.")
    elif item.price != product.base_price:
        item.changes.append("precio")
    if item.colors and item.colors != product.colors:
        item.changes.append(f"colores: {product.colors or '—'} → {item.colors}")
    if item.size_curve and item.size_curve != product.size_curve:
        item.changes.append(f"curva: {product.size_curve or '—'} → {item.size_curve}")
    if item.line and not product.category:
        item.changes.append(f"categoría: {item.line}")
    if product.status == Product.Status.PAUSED:
        if not item.pause:
            item.flags.append("Está pausado y figura disponible en la lista; no se reactiva solo.")
        item.pause = False
    if item.pause:
        item.changes.append("pausar")
    item.action = UPDATE if item.changes else UNCHANGED


def _plan_photos(item: Item, photos: list[str], matches: list[Product]) -> None:
    current = len(matches[0].images.all()) if len(matches) == 1 else 0
    if item.action != SKIPPED and not current:
        item.photos = list(dict.fromkeys(photos))[:MAX_IMAGES_PER_PRODUCT]
    item.photo_count = current or len(item.photos)
    if item.photos and item.action == UNCHANGED and item.product_id:
        item.action = UPDATE
    if item.photos and item.product_id:
        item.changes.append(f"{len(item.photos)} foto(s)")
