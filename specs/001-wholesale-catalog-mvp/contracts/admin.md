# Contract: Admin Panel (Django admin + Unfold)

What each admin screen MUST offer. Built with ModelAdmin/inlines/actions (constitution III).
UI language: Spanish (Argentina). Entities: [data-model.md](../data-model.md).

## Authentication (`/admin/login/`)

| Behavior | Requirement |
|---|---|
| Valid username + password of a staff user | Access to the admin index (US1 scenario 1) |
| Invalid credentials | Stay on login with an error message (US1 scenario 2) |
| 10 failed attempts from one IP (any usernames) | That IP is locked out for 15 minutes; generic lockout message (django-axes) |
| User/group management screens | Not registered in the admin. Accounts and passwords exist only via `createsuperuser` / `changepassword` |
| Sign-up / password reset by email | Not available. Accounts and passwords managed with `createsuperuser` / `changepassword` |

## Products (`/admin/catalog/product/`)

**List view**
- Columns: cover thumbnail, name, brand, base price (`ars` format), status, updated at.
- Search: name, brand, SKU.
- Filters: status (default view hides `deleted`; a "Eliminados" option shows only deleted), brand, category.
- Bulk actions: **Pausar**, **Reactivar**, **Eliminar** (soft delete), **Restaurar** (deleted → paused).
- Django's built-in "delete selected" action is removed, and the delete permission is denied for
  everyone, so no product can be physically removed.

**Add/change form**
- Required: name, brand, base price, currency (default ARS).
- Optional: SKU, size curve, min. bundle quantity, colors, category, description.
- Status shown as a field; transitions limited to those in the data-model lifecycle.
- Images inline: up to 5, ordered by `position`, first = cover. Each row validates size ≤ 5 MB and
  format (JPEG/PNG/WebP/HEIC). Errors are shown per image without losing the other fields.

## Client links (`/admin/links/clientlink/`)

**List view**
- Columns: client label, state badge (Activo / Vencido / Desactivado), expires on, number of
  products, public URL (copyable), updated at.
- Filters: state, expires on.
- Search: client label, code.
- Bulk actions: **Desactivar**, **Reactivar**.

**Add/change form**
- Fields: client label (required), expires on (optional date picker), is active.
- Read-only: code, full public URL with a copy button (after the first save), created/updated.
- Items inline (`LinkItem`): product picker (autocomplete; offers `active` and `paused`
  products only), discount % (0–60, up to 2 decimals), position. Rows for products deleted after
  being added stay listed and are marked as deleted.
- For each item row, a read-only preview of the current base price and resulting final price
  (computed with `catalog.pricing`, never stored).
- Validation errors:
  - Discount outside 0–60 → "El descuento debe estar entre 0% y 60%." (US2 scenario 3)
  - More than 2 decimals → "Máximo 2 decimales."
  - Same product twice → "Este producto ya está en el link."
- Saving with zero products is rejected ("Agregá al menos un producto.") (US2 scenario 1: "one or more products").

## Not in the admin (out of scope for the MVP)

Bulk import (Excel/PDF), multi-currency conversion, client accounts, order handling.
