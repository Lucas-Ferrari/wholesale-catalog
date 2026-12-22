# Feature map

The names to use for user-facing features, where they live, and which tests cover them.
Behavior is defined in [`specs/001-wholesale-catalog-mvp/`](../specs/001-wholesale-catalog-mvp/spec.md); grouping by
marca and línea in [`specs/005-grouped-client-view/`](../specs/005-grouped-client-view/spec.md); factories and dark mode in
[`specs/002-fabricas-modo-oscuro/`](../specs/002-fabricas-modo-oscuro/spec.md), as amended by
[`specs/007-integrate-factories/`](../specs/007-integrate-factories/spec.md) (marca = fábrica).
Add a row here when you add a feature. UI text is Spanish (Argentina).

Test paths are relative to `tests/`.

## Public (clients, no login, GET/HEAD only)

| Feature | URL | Tests |
|---|---|---|
| Catalog page (active link, 200) | `/c/<client-name>-<code>/` | `integration/test_public_link.py`, `property/test_link_state_props.py` |
| Line cards (two or more marca · línea groups; one group shows products directly) | same page | `integration/test_grouped_catalog.py` |
| One group's products, with a way back | `?marca=<brand>&linea=<line>` | `integration/test_grouped_catalog.py` |
| "Ver todo": all products under a heading per group | `?ver=todo` | `integration/test_grouped_catalog.py` |
| Large links (400+ products: constant queries, gzip) | same pages | `integration/test_grouped_catalog.py` |
| Discounted price (base struck through, final bigger, `-15%` badge) | same page | `integration/test_public_link.py`, `unit/test_pricing.py`, `property/test_pricing_props.py` |
| es-AR price format (`$ 48.237,51`) and discount label | same page and admin | `unit/test_money_filter.py` |
| Live prices (base price change shows on next request) | same page | `integration/test_public_link.py` |
| "No disponible" products (paused/deleted), sorted last in their group | same page | `integration/test_public_link.py`, `property/test_link_state_props.py` |
| Optional product fields and images omitted when blank | same page | `integration/test_public_link.py` |
| WhatsApp preview (Open Graph tags) | same page | `integration/test_public_link.py` |
| Brand: the factory's name on group cards, headings, product cards and detail; never its contact or notes | same page | `integration/test_public_factory_leak.py` |
| Product detail popover: all photos, color chips that jump to a tagged photo | same page | `integration/test_public_link.py` |
| Dark mode: follows the device, header toggle remembered on the device | all public pages | `integration/test_public_theme.py`, `unit/test_theme_css.py` |
| Privacy headers (`no-store`, `noindex`, `no-referrer`) | all link page states | `integration/test_public_link.py` |
| Canonical URL redirect (301: renamed, altered or missing name) | `/c/<code>/`, `/c/<old-name>-<code>/` | `integration/test_link_urls.py`, `property/test_link_state_props.py` |
| Link unavailable: expired or deactivated (410, same page) | `/c/<client-name>-<code>/` | `integration/test_public_link.py`, `unit/test_link_state.py`, `property/test_link_state_props.py` |
| Link not found (404) | unknown code, or any unknown path | `integration/test_public_link.py`, `property/test_link_state_props.py` |
| Too many failed lookups (429, unknown codes only) | `/c/<unknown-code>/` | `integration/test_ratelimit.py` |
| Product images (WebP renditions only) | `/media/r/<hash>-<480\\|1200>.webp` | `integration/test_media_view.py`, `unit/test_images.py` |
| Health check | `/healthz` | `integration/test_media_view.py` |

## Admin (two staff accounts)

| Screen / feature | URL | Tests |
|---|---|---|
| Login and lockout after 10 failures | `/admin/login/` | `integration/test_admin_auth.py` |
| No user or group screens | `/admin/auth/user/`, `/admin/auth/group/` (absent) | `integration/test_admin_auth.py` |
| Admin index and logout | `/admin/`, `/admin/logout/` | index: `integration/test_admin_auth.py`; logout: none (Django built-in) |
| Password change | `/admin/password_change/` | none (Django built-in) |
| Product list: factory column, factory/category filters, search by factory name | `/admin/catalog/product/` | `integration/test_product_admin.py` |
| Product list: Lista / Grilla toggle | `/admin/catalog/product/` | `integration/test_create_link_action.py` |
| "Asignar fábrica" action | `/admin/catalog/product/` | `integration/test_assign_factory.py`, `integration/test_admin_action_permissions.py` |
| "Crear link para cliente" action | `/admin/catalog/product/` | `integration/test_create_link_action.py`, `integration/test_link_bulk_add.py` |
| Factories: add/edit, bulk product entry (50 per page), delete refused while it has products | `/admin/catalog/factory/` | `integration/test_factory_admin.py`, `unit/test_factory.py` |
| Product list: status filter (deleted hidden by default) | `/admin/catalog/product/?estado=deleted` | `integration/test_product_admin.py` |
| Product actions: pause, reactivate, soft delete, restore | `/admin/catalog/product/` | `integration/test_product_admin.py` |
| Product add/edit, status transitions, no physical delete | `/admin/catalog/product/add/`, `/admin/catalog/product/<id>/change/` | `integration/test_product_admin.py`, `unit/test_models.py` |
| Product images inline (max 5, 5 MB, JPEG/PNG/WebP/HEIC) | same forms | `integration/test_product_admin.py`, `unit/test_images.py`, `unit/test_models.py` |
| Link list: state badges, state filter | `/admin/links/clientlink/` | `integration/test_link_admin.py`, `property/test_link_state_props.py` |
| Link list: search, expiry filter, copy URL button | `/admin/links/clientlink/` | none (URL value: `integration/test_link_admin.py`) |
| Link actions: deactivate, reactivate | `/admin/links/clientlink/` | `integration/test_link_admin.py` |
| Link add/edit: products, discounts 0–60, expiry, code and URL | `/admin/links/clientlink/add/`, `/admin/links/clientlink/<id>/change/` | `integration/test_link_admin.py`, `unit/test_models.py`, `unit/test_codes.py` |
| Link row price preview (`precio de lista → con descuento`) | same forms | none |
| Add all active products of factories / lines (`category`) with one discount, on save (snapshot) | same forms | `integration/test_link_bulk_add.py` |
| Large links (400+ products): 50 rows per page | `/admin/links/clientlink/<id>/change/?items-page=N` | `integration/test_link_bulk_add.py` |
| Supplier PDF import: upload, preview, confirm or discard ([spec](../specs/006-pdf-import/spec.md)) | `/admin/importer/importbatch/` | `integration/test_importer.py`, `unit/test_importer_parsers.py` |

## Command line

| Feature | Command | Tests |
|---|---|---|
| Create admin accounts | `manage.py createsuperuser` / `changepassword` | none (Django built-in) |
| Demo data for manual and UI checks | `manage.py seed_demo [--reset]` | `integration/test_seed_demo.py`; exercised by the `verify-ui` skill |
