# Data Model: Factories (Fábricas) & Client Dark Mode

Phase 1 output for [plan.md](plan.md). Delta against
[001 data-model.md](../001-wholesale-catalog-mvp/data-model.md); everything not listed here is
unchanged (ProductImage, ClientLink, LinkItem, the product status lifecycle, link states).

```text
Factory 1 ──── * Product 1 ──── * ProductImage
                    │
                    └── 1 ──── * LinkItem * ──── 1 ClientLink

Client theme choice: not in the database (browser localStorage only)
```

## Factory (`catalog.Factory`) — new

| Field | Type | Required | Rules |
|---|---|---|---|
| `id` | BigAutoField | auto | Internal only |
| `name` | CharField(120), verbose "nombre" | ✅ | Trimmed; 1–120 chars after trimming (FR-201) |
| `name_key` | TextField, `unique=True`, `editable=False` | auto | `factory_key(name)` = NFKC-normalize(trimmed name) → `casefold()`. Set in `clean()` and `save()`. Unbounded on purpose: NFKC/casefold can expand text far beyond 120 chars ([research §2](research.md)) |
| `contact` | CharField(200), verbose "contacto / teléfono" | — | Blank allowed; free text, no format validation (spec assumption) |
| `notes` | TextField, verbose "notas" | — | Blank allowed |
| `created_at` | DateTimeField(auto_now_add) | auto | UTC |
| `updated_at` | DateTimeField(auto_now) | auto | UTC |

**Meta**: `verbose_name = "fábrica"`, `verbose_name_plural = "fábricas"`, `ordering = ["name_key"]`.

**`__str__`**: `name`.

**Validation** (`Factory.clean()`):

| Rule | Error | Where |
|---|---|---|
| Name required (blank after trim) | Django "Este campo es obligatorio." | form field (strips) + model |
| Name > 120 chars | Django max-length message | form field / `max_length` |
| Another factory with the same `name_key` | `name`: "Ya existe una fábrica con ese nombre." | `clean()`; DB `UNIQUE(name_key)` as backstop |

**Deletion**: allowed only when no product references it (any status). Enforced by
`Product.factory` `on_delete=PROTECT` (FR-206).

**Visibility**: admin only. No public view, template, header or metadata reads it (FR-208).

**Derived (admin only, annotated)**: `product_count` = products with status `active` or `paused`.

## Product (`catalog.Product`) — changed

| Change | Before (001) | After (002) |
|---|---|---|
| Brand | `brand = CharField(120)` "marca / fábrica", required | **removed** |
| Factory | — | `factory = ForeignKey(Factory, on_delete=PROTECT, related_name="products", verbose_name="fábrica", db_index=False)`, required (FR-202). No separate FK index: `product_factory_name_idx` leads with `factory_id` |
| `Meta.ordering` | `["brand", "name"]` | `["name"]` (admin orders by `factory__name_key, name` explicitly) |
| Index | `product_brand_name_idx (brand, name)` | `product_factory_name_idx (factory, name)` |
| `__str__` | `"{name} ({brand})"` | `"{name} ({factory.name})"`; admin querysets `select_related("factory")`. `LinkItem.__str__` (`"{product} en {link}"`) therefore needs `select_related("product__factory", "link")` where rendered ([research §4](research.md)) |

All other fields, defaults (`status=active`, `currency=ARS`), validators (`base_price > 0`, 2 dp),
the `base_price > 0` check constraint and the status lifecycle are unchanged.

**Products created from the factory page inline**: `name`, `base_price` required; `sku`,
`size_curve`, `colors` optional; `factory` = parent; `status`/`currency` = model defaults
(`active`, `ARS`); no images (FR-209).

## Migration: brand text → factories (FR-204, SC-202)

Applied as `catalog/0002_factory` → `0003_backfill_factories` → `0004_product_factory_required`
([research §5](research.md)). `0004` first alters `brand` to `default=""` and only then removes it,
so that its reverse can re-add `brand` to a non-empty table. Only `0003` rewrites data; it MUST run only after the backup
verification in [quickstart.md](quickstart.md#deploy-backup-gated-constitution-development-workflow).

**Backfill algorithm (0003 forward)**, applied to products in every status:

1. For each product take `brand.strip()`. If empty, use `"Sin fábrica"`.
2. Group by key = NFKC-normalize → casefold of that trimmed value.
3. For each group, the factory name is the spelling (trimmed) used by the most products; on a tie,
   the spelling of the earliest product by `created_at`, then by `id`.
4. Create one `Factory(name, name_key)` per group; `contact` and `notes` empty.
5. `UPDATE catalog_product SET factory_id = … WHERE id IN (group ids)` per group (queryset
   `update()`, so `updated_at` and every other column stay as they were).
6. Assert no product is left without a factory (otherwise raise → transaction rolls back).

**Worked example** (from US1 scenario 5 and the edge cases):

| Product (created order) | brand | Key | Factory |
|---|---|---|---|
| 1 | `Calzados Sur` | `calzados sur` | **Calzados Sur** (2 of 3 use this spelling) |
| 2 | `calzados sur` | `calzados sur` | Calzados Sur |
| 3 | `Calzados Sur ` | `calzados sur` | Calzados Sur |
| 4 | ` pampa` | `pampa` | **pampa** (tie 1–1, product 4 is earliest) |
| 5 | `Pampa` | `pampa` | pampa |
| 6 | `   ` | `sin fábrica` | **Sin fábrica** |

Result: 3 factories; 6 products assigned; product, image, link and link-item counts unchanged.

**Reverse (0003 backward)**: `brand = factory.name` for each product. Spelling variants merged in
step 3 come back as the canonical name (lossy by design; real rollback = restore the pre-deploy
backup).

**Post-conditions checked in tests and after deploy (SC-202)**:

- `Product.objects.filter(factory__isnull=True).count() == 0` (and the column is NOT NULL after 0004)
- `Factory.objects.count() == number of distinct brand keys before` (+1 only if empty brands existed and no "Sin fábrica" brand did)
- Counts of `Product`, `ProductImage`, `ClientLink`, `LinkItem` identical before/after
- Every product's `base_price`, `status`, `updated_at` identical before/after

## Client theme choice — not stored by the system

| Aspect | Value |
|---|---|
| Where | Browser `localStorage`, key `catalog-theme`, per origin |
| Values | `"light"`, `"dark"`; absent/any other value = follow device (`prefers-color-scheme`) |
| Written by | `static/public/theme.js` on toggle click only |
| Read by | Inline head script (before first paint) and `theme.js` |
| Sent to server | Never (no cookie, no request, FR-216) |
| Storage unavailable | Toggle still switches the current page view; nothing persisted (spec edge case) |

**State** (per device/browser):

```text
            toggle                          toggle
 follow device ─────► explicit (opposite of current) ◄────► explicit (other)
 (no saved value)      saved in localStorage                saved in localStorage
```

There is no UI path back to "follow device" (clearing site data does it); a saved choice wins over
later changes of the phone setting (spec edge case).

## Validation summary (new rules)

| Rule | Where it's enforced | Source |
|---|---|---|
| Factory name required, ≤ 120, trimmed | Form field + model `max_length` + `clean()`/`save()` strip | FR-201 |
| Factory name unique ignoring case/spaces | `Factory.clean()` + DB `UNIQUE(name_key)` + IMMEDIATE transactions | FR-201, edge case |
| Product requires a factory | Model FK NOT NULL + required form field | FR-202 |
| Factory with products can't be deleted | `on_delete=PROTECT` + admin protected-objects page | FR-206 |
| Inline rows validated like the product form, all-or-nothing | Same model validators; admin `all_valid` + `transaction.atomic` | FR-210 |
| Assign action changes only `factory` (+ `updated_at`) | Single `update()` on the selected queryset | FR-211 |
| Factory never in public output | Public views don't query it; leak tests | FR-208, SC-204 |
