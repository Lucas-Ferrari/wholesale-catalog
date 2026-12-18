# Contract: Admin Panel — delta vs 001

Changes to [001 contracts/admin.md](../../001-wholesale-catalog-mvp/contracts/admin.md). Sections
not mentioned here (authentication, client links list/form apart from the product picker, images)
are unchanged. Built only with ModelAdmin, inlines, filters, actions and autocomplete
(constitution III). UI language: Spanish (Argentina). Entities: [data-model.md](../data-model.md).

## Factories (`/admin/catalog/factory/`) — new

Appears in the sidebar under **Catálogo** as **Fábricas**.

**List view**

| Element | Requirement |
|---|---|
| Columns | name, contact ("contacto / teléfono"), "productos" = count of non-deleted products (FR-205) |
| Order | by name, case-insensitive (`name_key`) |
| Search | by name (FR-205); also powers the product form's factory autocomplete |
| Bulk actions | Django's "Eliminar fábricas seleccionadas": factories with products (any status) are refused on the confirmation page, which lists the protected products (FR-206) |

**Add/change form**

| Field | Rules |
|---|---|
| Nombre | Required, trimmed, ≤ 120 chars. Duplicate ignoring case/accents composition/surrounding spaces → **"Ya existe una fábrica con ese nombre."** on the field (US1 scenario 2) |
| Contacto / teléfono | Optional free text |
| Notas | Optional |

**Products inline ("Productos de esta fábrica")** — FR-209, FR-210, US3

| Behavior | Requirement |
|---|---|
| Rows listed | The factory's **non-deleted** products (active + paused), ordered by name; 50 per inline page |
| Empty rows | 3 on every page, plus the inline's add-row button to add more (Django es-AR text "Agregar otro/a Producto": Django capitalizes the inline's `verbose_name`) |
| Columns | nombre / modelo*, precio base*, SKU / código, curva de talles, colores, estado (read-only), link to the full product form |
| New rows | Saved as `active`, currency `ARS`, factory = this factory, no images |
| Validation | Same as the product form: name required; base price required, > 0 ("El precio debe ser mayor a 0."), max 2 decimals; max lengths |
| Any invalid row | Nothing is saved (neither the factory changes nor any row); errors shown on the offending rows; all typed rows keep their values |
| Delete | No delete checkbox (products are never physically deleted; status changes stay on the product list) |
| Photos, description, category, min. quantity | Through the row's link to the product form (US3 scenario 4) |

**Delete (single)**: factory with ≥ 1 product in any status → Django's protected-objects page
listing those products, nothing deleted. Factory with no products → normal confirmation → deleted.

## Products (`/admin/catalog/product/`) — changed

**List view**

| Element | 001 | 002 |
|---|---|---|
| Columns | cover, name, **brand**, base price, status, updated at | cover, name, **fábrica**, base price, status, updated at (FR-207) |
| Default order | brand, name | fábrica name (case-insensitive, `factory__name_key`), product name |
| Search | name, brand, SKU | name, SKU, **factory name** (FR-207) |
| Filters | status, **brand**, category | status, **fábrica** (dropdown with search), category |
| Bulk actions | Pausar, Reactivar, Eliminar, Restaurar | same + **Asignar fábrica** |

**"Asignar fábrica" action** (FR-211, US3 scenarios 5–6)

1. Admin selects products (any status, including via "Eliminados" filter or "select all N") and
   runs **Asignar fábrica**.
2. Intermediate page (admin layout) titled "Asignar fábrica":
   - "Vas a asignar {n} producto(s) a una fábrica." + list of the selected products with their
     current factory (for large selections, the first 50 and "y {rest} más").
   - Required select **Fábrica** (all factories, alphabetical). Submitting without a choice → field
     error "Este campo es obligatorio.", page shown again with the same selection.
   - Buttons: **Asignar** (submit) and **Cancelar** (link back to the product list with the same
     filters; no data sent, nothing changes).
   - Form contract (Django only runs a confirmed action when `_selected_action` is non-empty):
     posts to the product list URL **with its current querystring**; hidden fields
     `action=assign_factory`, `post=yes`, no `index` field, and always ≥ 1 `_selected_action`
     (all selected ids; with "select all N" also `select_across=1`, and the visible page's ids
     are enough because Django then uses the whole filtered list).
3. On **Asignar**: every selected product gets the chosen factory in one statement; only
   `factory` and `updated_at` change (price, status, images, link entries untouched). Back on the
   list:
   - success: "{changed} producto(s) asignado(s) a «{fábrica}»."
   - if some already belonged to it: "{unchanged} producto(s) ya estaban en esa fábrica." (info,
     not an error)

**Add/change form**

| Element | 001 | 002 |
|---|---|---|
| Required fields | name, **brand**, base price, currency | name, **fábrica**, base price, currency (FR-202) |
| Fábrica widget | — | Autocomplete searching factories by name (FR-203), with a "+" button that opens the factory form in a popup and selects the new factory on save (US1 scenario 4; the selection is admin client-side JS, verified manually). Empty → "Este campo es obligatorio." |

Everything else on the product form (status transitions, images inline, optional fields) is
unchanged.

## Client links — product picker (changed)

| Behavior | 002 requirement |
|---|---|
| Autocomplete matches | product name, SKU **and factory name** (FR-207) |
| Option label | "{product name} ({factory name})" |
| Offered products | Still only `active` and `paused` (deleted excluded), as in 001 |

The factory label is admin-only; it never reaches the public page
([public-routes.md](public-routes.md)).

## Not in the admin (out of scope for 002)

Per-factory price increases or discounts, Excel/PDF imports, factory-level permissions.
