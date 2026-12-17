# Implementation Plan: Factories (Fábricas) & Client Dark Mode

**Branch**: `002-fabricas-modo-oscuro` | **Date**: 2026-12-17 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/002-fabricas-modo-oscuro/spec.md`

## Summary

Two independent changes on top of the 001 MVP.

1. **Factories.** A new `catalog.Factory` model (name, optional contact and notes) replaces the
   free-text `Product.brand`. `Product.factory` becomes a required `ForeignKey(PROTECT)`.
   Case-insensitive uniqueness is enforced through a stored, Unicode-aware key (`name_key` =
   NFKC + casefold of the trimmed name) with a DB `UNIQUE` constraint, because SQLite's `lower()`
   and `LIKE` only fold ASCII. Three migrations add the model and a nullable FK, backfill one
   factory per distinct brand (most frequent spelling, ties by earliest product, empty →
   "Sin fábrica"), then make the FK required and drop `brand`. Admin work stays inside the Django
   admin with Unfold (constitution III): a `FactoryAdmin` with a paginated tabular inline of
   products (≥ 3 empty rows), an "Asignar fábrica" changelist action with an intermediate
   confirmation page (whose confirm POST always carries `_selected_action`, see research §9),
   factory autocomplete with "add" popup on the product form, and factory
   search/filter/column on the product list. The factory is never loaded by public views and the
   brand line is removed from client cards; a sentinel-based test inspects every public page and
   asserts that no public request even queries the factory table.
2. **Client dark mode.** `static/public/catalog.css` moves all colors to custom properties with a
   light set, a dark set under `@media (prefers-color-scheme: dark)` (works without JS), and
   `html[data-theme=light|dark]` overrides. A ~150-byte inline script in `<head>` applies the saved
   choice from `localStorage` before first paint; a small deferred static file
   (`static/public/theme.js`) reveals and wires the toggle button, which is rendered with `hidden`
   so it never shows without JS. The light palette's "faint" color is darkened because it fails
   WCAG AA today (2.94:1). Nothing is sent to the server.

The data migration rewrites data, so the deploy is gated on a concrete backup verification
(restore the Litestream replica, `integrity_check`, compare row counts, rehearse the migration on
the restored copy, plus a Railway volume backup right before deploy). Rollback restores that
Railway volume backup and first points Litestream at a fresh replica path, so the post-migration
replica can never be restored by accident ([research §6](research.md)). See
[quickstart.md § Deploy](quickstart.md#deploy-backup-gated-constitution-development-workflow).

Details and alternatives: [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.14 (3.14.11 in `uv.lock` environment)

**Primary Dependencies**: unchanged from 001. Django 6.1.x (6.1.4), django-unfold 0.112.x
(0.112.0, incl. `unfold.contrib.filters` already installed), whitenoise, gunicorn, Pillow,
pillow-heif, django-axes; Litestream 0.5.x binary. **No new dependency** ([research §1](research.md)).

**Storage**: SQLite (WAL, `transaction_mode=IMMEDIATE`) at `/data/db.sqlite3`, replicated by
Litestream to S3-compatible storage. One new table (`catalog_factory`), one changed table
(`catalog_product`: `brand` → `factory_id`).

**Testing**: pytest 9.2 + pytest-django 4.14 (`uv run pytest`). Migration tests use Django's
`MigrationExecutor` directly (no `django-test-migrations` dependency), run with
`@pytest.mark.django_db(transaction=True)` and migrate forward to the latest state at teardown
([research §5](research.md)).

**Target Platform**: unchanged: one Docker image on Railway, one replica, one volume. Client
pages: mobile browsers incl. WhatsApp in-app browsers (iOS WKWebView, Android Custom Tabs).

**Project Type**: server-rendered Django monolith (admin + public templates).

**Performance Goals**: unchanged public budget (≤ 300 ms p95 for a 100-product link; the public
query count does not grow). Factory admin page renders ≤ 50 existing product rows per page
(Unfold inline `per_page`) plus 3 empty rows. Theme assets: inline head script < 200 bytes,
`theme.js` < 1.5 KB unminified, served by whitenoise with an immutable hashed name.

**Constraints**: ≤ 512 MB RAM; no JS/CSS build step; public routes GET/HEAD only with
`no-store`/`noindex`/`no-referrer`; JS only as progressive enhancement; the factory must never
appear in any public response; `DATA_UPLOAD_MAX_NUMBER_FIELDS` stays at Django's default 1000
(the inline pagination and the action's `select_across` handling keep every POST under it).

**Scale/Scope**: 2 admins; ~2,000 products; expected tens of factories (≤ ~200); a single factory
may own a few hundred products.

No `NEEDS CLARIFICATION` items remain; assumptions are recorded in [research.md §16](research.md).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Gate | Pre-research | Post-design |
|---|---|---|---|
| I. Simple Monolith First | No new service, process, broker or build step | ✅ | ✅ One new model in the existing `catalog` app; one static JS file; no build step |
| II. Money Is Exact | `Decimal` only; derived prices never stored; pricing in one place | ✅ | ✅ Inline product rows reuse the model's `DecimalField(12,2)` + `MinValueValidator(0.01)`; pricing untouched; "Asignar fábrica" changes only `factory_id` (+ `updated_at`) |
| III. Admin first / custom client pages | Unfold ModelAdmin, inlines, filters, actions; public pages readable without JS, no admin assets | ✅ | ✅ All factory features are ModelAdmin/inline/action/autocomplete. The action's intermediate page is a standard Django "action returns a response" template extending `admin/base_site.html` (same pattern as `delete_selected`), not a custom admin view. Dark mode works with JS off; toggle is progressive enhancement |
| IV. Secure public links | Read-only public routes, headers unchanged, no new public endpoint | ✅ | ✅ Theme choice stays in `localStorage`; no cookie, no endpoint (FR-216). Factory never queried by public views ([contracts/public-routes.md](contracts/public-routes.md)) |
| V. Tested business rules | Lifecycle, link states etc. stay covered; new rules tested | ✅ | ✅ Test plan in [quickstart.md](quickstart.md#automated-tests-constitution-v): migration grouping, uniqueness, PROTECT, inline atomicity, action, factory leak, theme markup, contrast |
| VI. Human-confirmed imports | Imports staged and confirmed | ✅ N/A | ✅ N/A. The inline table is manual entry, not an import; "Asignar fábrica" has an explicit confirmation page anyway |
| Workflow: data-rewriting migration only after verified backup | Concrete pre-deploy backup verification | ✅ | ✅ [research §6](research.md), [quickstart.md § Deploy](quickstart.md#deploy-backup-gated-constitution-development-workflow) |
| Constraints: dependencies justified | No new packages | ✅ | ✅ `unfold.contrib.filters` is already in `INSTALLED_APPS` |
| Constraints: locale | UI strings es-AR | ✅ | ✅ All new strings listed in [contracts/admin.md](contracts/admin.md) |

**Result**: PASS. No violations, Complexity Tracking empty.

## Project Structure

### Documentation (this feature)

```text
specs/002-fabricas-modo-oscuro/
├── plan.md              # This file
├── research.md          # Phase 0: decisions, alternatives, assumptions
├── data-model.md        # Phase 1: Factory, Product delta, migration algorithm
├── quickstart.md        # Phase 1: tests, manual scenarios, backup-gated deploy
├── contracts/
│   ├── admin.md         # Admin delta vs 001 (factories, product list/form, action, link picker)
│   └── public-routes.md # Public delta vs 001 (no brand, theme, factory never exposed)
├── checklists/requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks, not created here)
```

### Source Code (repository root)

```text
catalog/
├── models.py                    # + Factory, factory_key(); Product.brand → Product.factory (FK, PROTECT)
├── admin.py                     # + FactoryAdmin, FactoryProductInline, AssignFactoryForm,
│                                #   ProductAdmin: factory column/filter/search/autocomplete, action
├── templates/admin/catalog/product/
│   └── assign_factory.html      # intermediate page of "Asignar fábrica" (extends admin/base_site.html)
├── management/commands/seed_demo.py   # demo factories instead of brand text
└── migrations/
    ├── 0002_factory.py                  # CreateModel Factory + nullable Product.factory
    ├── 0003_backfill_factories.py       # RunPython forward/reverse (data rewrite)
    └── 0004_product_factory_required.py # FK NOT NULL, drop brand, ordering/index swap

links/
├── admin.py                     # select_related("product__factory", "link") for picker/inline labels
└── templates/links/
    ├── base_public.html         # color-scheme meta, head theme script, toggle button, theme.js
    └── link_detail.html         # brand line removed

static/public/
├── catalog.css                  # color tokens light/dark, toggle styles, .card__brand removed
└── theme.js                     # NEW: toggle (progressive enhancement)

tests/
├── conftest.py                  # + make_factory; make_product uses a factory
├── unit/
│   ├── test_factory.py          # key normalization, uniqueness, length, PROTECT
│   ├── test_factory_migration.py# backfill grouping/tie/empty/counts/reverse (MigrationExecutor,
│   │                            #   transaction=True, re-migrate to latest at teardown)
│   └── test_theme_css.py        # dark blocks in sync + WCAG contrast of listed pairs
└── integration/
    ├── test_factory_admin.py    # CRUD, duplicate msg, delete refusal, inline bulk entry
    ├── test_assign_factory.py   # action: page, confirm, counts, cancel, select_across (+ empty _selected_action)
    ├── test_product_admin.py    # updated: factory required, filter/search/column, autocomplete
    ├── test_link_admin.py       # updated: picker matches factory name, still hides deleted
    ├── test_public_factory_leak.py # sentinel absent from every public page + no factory SQL
    └── test_public_theme.py     # head script before CSS, hidden toggle, meta, theme.js served
```

**Structure Decision**: Factory lives in the existing `catalog` app (it is catalog data and the
product FK points to it; `links` keeps depending only on `catalog`). The public side changes only
templates and static files in `links` and `static/public`. No new app.

## Complexity Tracking

> No constitution violations. Nothing to justify.
