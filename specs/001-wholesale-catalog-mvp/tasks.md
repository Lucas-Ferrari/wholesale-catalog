---

description: "Task list for the Wholesale Product Catalog & Custom Client Links MVP"
---

# Tasks: Wholesale Product Catalog & Custom Client Links (MVP)

**Input**: Design documents from `/specs/001-wholesale-catalog-mvp/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Included. Constitution principle V requires automated tests for pricing, discount
bounds, link states, the product lifecycle and URL resolution. Test tasks come before the code
they cover and MUST fail before it is implemented. The required cases are listed in
[quickstart.md § Automated tests](quickstart.md).

**Organization**: All four models live in the Foundational phase so each user story can be built
and tested on its own (US3 tests create links directly, without the admin from US2).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on unfinished tasks)
- **[Story]**: User story from spec.md (US1, US2, US3)
- Paths are relative to the repository root and follow [plan.md § Source Code](plan.md)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project skeleton, pinned dependencies, configuration

- [X] T001 Create `pyproject.toml` for uv with the runtime dependencies and versions pinned in [research.md §1](research.md) (Django 6.1.x, django-unfold 0.112.x, Pillow 13.x, pillow-heif 1.9.x, django-axes 9.1.x, whitenoise 6.12.x, gunicorn 27.x), a dev group with pytest 9.x and pytest-django 4.14.x, and `[tool.pytest.ini_options]` with `DJANGO_SETTINGS_MODULE = "config.settings"`; then generate `uv.lock` with `uv lock`
- [X] T002 Create the Django skeleton: `manage.py`, `config/__init__.py`, `config/settings.py`, `config/urls.py`, `config/wsgi.py`, and the apps `catalog/` and `links/` (each with `__init__.py`, `apps.py`, `migrations/__init__.py`), plus empty `tests/__init__.py`, `tests/unit/__init__.py`, `tests/integration/__init__.py`
- [X] T003 [P] Create `.gitignore` (`.venv/`, `data/`, `.env`, `__pycache__/`, `staticfiles/`, `*.sqlite3*`) and `.env.example` documenting every variable from [research.md §15](research.md) plus `LITESTREAM_REPLICA_URL` and the bucket credential variables, with safe local defaults and a comment per variable
- [X] T004 Implement `config/settings.py` reading all configuration from environment variables via small helper functions (no extra package): `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `SITE_URL`, `SITE_NAME`, `DATA_DIR`, `TRUSTED_PROXY_HOPS`; `LANGUAGE_CODE="es-ar"`, `TIME_ZONE="America/Argentina/Buenos_Aires"`, `USE_TZ=True`; SQLite at `DATA_DIR/db.sqlite3` with the `OPTIONS` from [research.md §5](research.md); `MEDIA_ROOT=DATA_DIR/media`; whitenoise in `MIDDLEWARE` and `STORAGES`; `CACHES` using the database cache backend; logging to stdout; `INSTALLED_APPS` with `unfold` before `django.contrib.admin`, plus `axes`, `catalog`, `links`; `SECURE_PROXY_SSL_HEADER`, secure cookies and HSTS when `DEBUG` is false
- [X] T005 Add a smoke test in `tests/test_smoke.py` (settings load, `manage.py check` passes), then run `uv run pytest` and `uv run python manage.py collectstatic --noinput` on Django 6.1 to close the compatibility risk from [research.md §1](research.md); if whitenoise or pytest-django fail, pin Django 6.0.x in `pyproject.toml` and record the outcome in `specs/001-wholesale-catalog-mvp/research.md`

**Checkpoint**: `uv run pytest` passes and `manage.py check` reports no issues

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Models, pricing, codes, routing and auth configuration that every story uses

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

### Tests for the foundation (write first, must fail)

- [X] T006 [P] Write unit tests for `final_price` in `tests/unit/test_pricing.py` covering the Pricing row of [quickstart.md § Automated tests](quickstart.md) (0 %, 15 % of 48237.50 → 41001.88, half-up at the third decimal, 60 %, 12.75 %) and asserting results are `Decimal` with exactly 2 decimal places
- [X] T007 [P] Write unit tests for the `ars` template filter in `tests/unit/test_money_filter.py` (`48237.51` → `$ 48.237,51`, `0` → `$ 0,00`, `1000000` → `$ 1.000.000,00`)
- [X] T008 [P] Write unit tests for code and slug generation in `tests/unit/test_codes.py`: codes are 8 characters from `abcdefghjkmnpqrstuvwxyz23456789` only; `Zapatería Núñez` → `zapateria-nunez`; long labels truncated to ≤ 50 characters at a hyphen; a symbols-only label gives an empty slug
- [X] T009 [P] Write model tests in `tests/unit/test_models.py`: `LinkItem` DB check constraint rejects a `discount_pct` above 60 saved directly; unique (`link`, `product`) enforced; `ClientLink.code` assigned on create and unchanged on later saves; `ClientLink.public_path` with and without a name slug; `Product.is_available` per status; `ProductImage` `clean()` rejects a 6th image

### Implementation for the foundation

- [X] T010 [P] Implement `final_price(base, discount_pct)` in `catalog/pricing.py` per [research.md §9](research.md); it is the only price function in the codebase (constitution II)
- [X] T011 [P] Implement the `ars` filter in `catalog/templatetags/__init__.py` and `catalog/templatetags/money.py` per [research.md §9](research.md), independent of Django locale settings
- [X] T012 [P] Implement `generate_code()` (with `secrets.choice`) and `client_name_slug(label)` in `links/codes.py` per [research.md §8](research.md)
- [X] T013 Create the `Product` model in `catalog/models.py` with the fields, choices, defaults, validators and indexes defined in data-model.md for `Product.name`, `Product.brand`, `Product.base_price`, `Product.currency`, `Product.status`, `Product.sku`, `Product.size_curve`, `Product.min_bundle_qty`, `Product.colors`, `Product.category`, `Product.description`, `Product.created_at`, `Product.updated_at`; add a queryset with `not_deleted()` / `deleted()` and the derived `is_available` property; Spanish `verbose_name`s
- [X] T014 Create the `ProductImage` model in `catalog/models.py` with data-model.md fields `ProductImage.product`, `ProductImage.original`, `ProductImage.rendition_480`, `ProductImage.rendition_1200`, `ProductImage.position`, `ProductImage.created_at`, default ordering (`position`, `id`) and a `clean()` enforcing the 5-images-per-product rule (rendition generation comes in US1)
- [X] T015 Create the `ClientLink` and `LinkItem` models in `links/models.py` with data-model.md fields `ClientLink.client_label`, `ClientLink.code` (default from `links/codes.py`, unique, not editable), `ClientLink.is_active`, `ClientLink.expires_on`, `ClientLink.created_at`, `ClientLink.updated_at`, `LinkItem.link`, `LinkItem.product` (PROTECT), `LinkItem.discount_pct`, `LinkItem.position`; the unique (`link`, `product`) constraint and the `discount_pct` check constraint; derived `name_slug`, `public_path` and `state` (precedence deactivated > expired > active using `timezone.localdate()`); regenerate `code` on the rare unique collision
- [X] T016 Generate initial migrations `catalog/migrations/0001_initial.py` and `links/migrations/0001_initial.py` with `uv run python manage.py makemigrations`, and confirm `migrate` + `createcachetable` succeed on an empty `DATA_DIR`
- [X] T017 Create `tests/conftest.py` with fixtures: `make_product(**overrides)`, `make_link(items=[(product, discount)], **overrides)`, an authenticated superuser `admin_client`, a `frozen_localdate` helper that patches `django.utils.timezone.now` to a given Argentina-local datetime, and a `tmp_media` fixture pointing `MEDIA_ROOT` at a temporary directory
- [X] T018 Configure django-axes in `config/settings.py` (lockout per client IP after 10 failures for 15 minutes, regardless of username, client IP from `X-Forwarded-For` honoring `TRUSTED_PROXY_HOPS`, axes middleware and authentication backend) per [research.md §7](research.md)
- [X] T019 Configure Unfold in `config/settings.py` (`UNFOLD` site title/header from `SITE_NAME`, Spanish labels, sidebar entries for Productos and Links), and unregister `django.contrib.auth` `User` and `Group` from the admin in `catalog/admin.py` so accounts can only be created with management commands (constitution IV)
- [X] T020 Wire routes in `config/urls.py` (`/admin/`, the `/c/` `re_path` from [research.md §8](research.md) and `/media/r/<filename>`, both pointing at placeholder views in `links/views.py` that return 404 until T039/T040 replace them, plus `/healthz`) and implement the `/healthz` view in `links/views.py` per [contracts/public-routes.md § /healthz](contracts/public-routes.md)

**Checkpoint**: `uv run pytest` passes for T006–T009; migrations apply; admin login page loads at `/admin/`

---

## Phase 3: User Story 1 - Manage Base Product Catalog (Priority: P1) 🎯 MVP

**Goal**: Administrators log in and fully manage products and their images, including the
pause/reactivate/delete/restore lifecycle.

**Independent Test**: Log in, create a product with required and optional fields and images,
change its base price, pause/reactivate it, delete and restore it, and confirm everything
persists in the admin catalog ([quickstart.md § US1](quickstart.md)).

### Tests for User Story 1 (write first, must fail)

- [X] T021 [P] [US1] Write integration tests for admin authentication in `tests/integration/test_admin_auth.py`: valid credentials reach the admin index; invalid credentials show an error; 10 failures from one IP lock that IP out, including when the failures are spread across different usernames; `/admin/auth/user/` and `/admin/auth/user/add/` return 404 for a logged-in superuser ([contracts/admin.md § Authentication](contracts/admin.md))
- [X] T022 [P] [US1] Write integration tests for the product admin in `tests/integration/test_product_admin.py`: create with required fields only → `active`; pause, reactivate, soft delete and restore actions produce the transitions in data-model.md `Product.status` lifecycle (restore → `paused`); the default list hides deleted products and the "Eliminados" filter shows them; `delete_selected` is absent and the delete view returns 403; editing `base_price` persists
- [X] T023 [P] [US1] Write unit tests for image handling in `tests/unit/test_images.py` using images generated in the test with Pillow and pillow-heif: a file over 5 MB is rejected; a non-image or unsupported format is rejected even with a `.jpg` extension; HEIC is accepted; 480 px and 1200 px WebP renditions are created with content-hash names; replacing the original regenerates renditions; deleting the image removes original and rendition files

### Implementation for User Story 1

- [X] T024 [US1] Implement `catalog/images.py`: register the pillow-heif opener; `validate_image(file)` enforcing the limits on data-model.md `ProductImage.original` by inspecting content; `generate_renditions(image)` producing the files referenced by data-model.md `ProductImage.rendition_480` and `ProductImage.rendition_1200` (EXIF orientation applied, metadata stripped, WebP quality ~80, names `<hash>-480.webp` / `<hash>-1200.webp` under `MEDIA_ROOT/renditions/`); `delete_files(image)` ([research.md §6](research.md))
- [X] T025 [US1] Hook `catalog/images.py` into `ProductImage` in `catalog/models.py`: validator on `original`, renditions generated on save when the original is new or changed, files removed on delete
- [X] T026 [US1] Implement `ProductAdmin` (Unfold `ModelAdmin`) in `catalog/admin.py` per [contracts/admin.md § Products](contracts/admin.md): list columns (cover thumbnail from the 480 px rendition, name, brand, base price via the `ars` filter, status, updated at), search, a status filter whose default excludes deleted plus an "Eliminados" option, brand and category filters, the four bulk actions, `delete_selected` removed and `has_delete_permission` returning `False`, and a form `clean()` that only allows the data-model.md `Product.status` transitions
- [X] T027 [US1] Add the `ProductImage` inline to `ProductAdmin` in `catalog/admin.py` (`max_num=5`, ordered by data-model.md `ProductImage.position`, thumbnail preview, per-image validation errors without losing other form data)

**Checkpoint**: T021–T023 pass; the US1 manual scenarios in quickstart.md work in the browser

---

## Phase 4: User Story 2 - Create and Manage Custom Client Links with Discounts (Priority: P2)

**Goal**: Administrators build client links with a product selection, per-product discounts and
an optional expiry, then deactivate/reactivate them from the link list.

**Independent Test**: Create a link with several products and valid discounts, confirm the URL
is generated, try invalid discounts, set an expiry, then deactivate and reactivate the link
([quickstart.md § US2](quickstart.md)).

### Tests for User Story 2 (write first, must fail)

- [X] T028 [P] [US2] Write unit tests for link state in `tests/unit/test_link_state.py` using `frozen_localdate`: expiry today → `active` at 23:59:59 Argentina time and `expired` at 00:00:00 the next day; expiry yesterday → `expired`; no expiry → `active`; deactivated and past its date → `deactivated`
- [X] T029 [P] [US2] Write integration tests for the link admin in `tests/integration/test_link_admin.py`: creating a link with products shows the generated code and public URL; discounts `-0.01`, `60.01` and `12.345` are rejected with the messages in [contracts/admin.md § Client links](contracts/admin.md) while `0`, `60` and `12.75` are accepted; the same product twice is rejected; saving with zero products is rejected; the product autocomplete excludes deleted products; the Desactivar/Reactivar actions change `is_active`; the list shows the right state badge

### Implementation for User Story 2

- [X] T030 [US2] Restrict the product autocomplete in `catalog/admin.py`: `search_fields` on `ProductAdmin` and a `get_search_results` override that excludes deleted products when the request comes from the link item autocomplete (data-model.md `LinkItem.product` picker rule)
- [X] T031 [US2] Implement `ClientLinkAdmin` (Unfold `ModelAdmin`) in `links/admin.py` per [contracts/admin.md § Client links](contracts/admin.md): list columns (client label, state badge from `ClientLink.state`, data-model.md `ClientLink.expires_on`, product count, copyable public URL, updated at), state and expiry filters, search on data-model.md `ClientLink.client_label` and `ClientLink.code`, Desactivar/Reactivar actions toggling data-model.md `ClientLink.is_active`, and read-only code, full URL (built from `SITE_URL` + `public_path`) and timestamps
- [X] T032 [US2] Implement the `LinkItem` inline in `links/admin.py`: autocomplete for data-model.md `LinkItem.product`, editable data-model.md `LinkItem.discount_pct` and `LinkItem.position`, read-only current base price and final price computed with `catalog.pricing.final_price`, and a visible marker on rows whose product is deleted
- [X] T033 [US2] Add inline formset validation in `links/admin.py` with the exact Spanish messages from [contracts/admin.md](contracts/admin.md): at least one product, no duplicate product, discount range and max 2 decimals (form-level messages on top of the data-model.md `LinkItem.discount_pct` validators)

**Checkpoint**: T028–T029 pass; the US2 manual scenarios in quickstart.md work in the browser

---

## Phase 5: User Story 3 - View Public Custom Client Catalog (Priority: P3)

**Goal**: Clients open the shared link without logging in and see the curated, mobile-first
catalog with live prices; unavailable, expired, deactivated and unknown links behave as specified.

**Independent Test**: With links created through fixtures, open each state (active with
discounts, products paused, all unavailable, expired, deactivated, unknown, renamed) and verify
the responses in [contracts/public-routes.md](contracts/public-routes.md) and the US3 scenarios
in [quickstart.md](quickstart.md).

### Tests for User Story 3 (write first, must fail)

- [X] T034 [P] [US3] Write integration tests for the public link page in `tests/integration/test_public_link.py`: active → 200 with discounted cards showing a struck-through base price, a larger final price and the badge, and 0 % cards showing only the base price; paused/deleted products labeled "No disponible" and listed after available ones by `position`; all products unavailable → still 200; blank optional fields and missing images produce no empty labels or placeholders; a base price change shows on the next request; headers `Cache-Control: no-store`, `X-Robots-Tag: noindex, nofollow`, `Referrer-Policy: no-referrer`; Open Graph tags on active links; deactivated and expired → 410 with no client name anywhere in the HTML; unknown code → 404; `POST` → 405
- [X] T035 [P] [US3] Write integration tests for URL resolution in `tests/integration/test_link_urls.py`: canonical URL → 200; outdated or altered name → 301 to canonical; code only → 301; after renaming `client_label` the old URL → 301 to the new one; a symbols-only label → canonical `/c/<code>/`
- [X] T036 [P] [US3] Write integration tests for the failed-lookup limiter in `tests/integration/test_ratelimit.py`: 20 unknown codes from one IP → 404 each; the 21st unknown code → 429 with `Retry-After`; a valid link requested from that same blocked IP still → 200 (and an expired one → 410); valid links, 301s and 410s never count; a different IP is unaffected; the client IP is taken from `X-Forwarded-For` according to `TRUSTED_PROXY_HOPS`
- [X] T037 [P] [US3] Write integration tests for rendition serving in `tests/integration/test_media_view.py`: an existing `<hash>-480.webp` → 200 with `image/webp` and the immutable cache header; a missing file, a non-matching name, a path traversal attempt and any `originals/` path → 404

### Implementation for User Story 3

- [X] T038 [US3] Implement `links/ratelimit.py` per [research.md §7](research.md): `client_ip(request)` honoring `TRUSTED_PROXY_HOPS`, `is_blocked(ip)` and `record_failure(ip)` on the database cache (20 failures per 10-minute window)
- [X] T039 [US3] Implement the public link view in `links/views.py` following the order of checks in [contracts/public-routes.md](contracts/public-routes.md): lookup by data-model.md `ClientLink.code` first; only when it's not found, check/record the failed-lookup limit (429/404); otherwise 301 to `public_path` when the name part differs, state check (410), then render with items prefetched, each item's price from `catalog.pricing.final_price` using data-model.md `LinkItem.discount_pct`, and the public ordering by data-model.md `LinkItem.position` (available first); set the common headers on every response; allow only GET/HEAD
- [X] T040 [US3] Implement the rendition view in `links/views.py` (filename regex and directory restriction from [contracts/public-routes.md § /media/r/](contracts/public-routes.md), `FileResponse` with the immutable cache header) and register a `handler404` in `config/urls.py` that renders the generic not-found page
- [X] T041 [P] [US3] Create the public templates in `links/templates/links/`: `base_public.html` (robots meta, Open Graph blocks, link to `public/catalog.css`, no admin assets, no JavaScript), `link_detail.html` (cards per [contracts/public-routes.md § 200](contracts/public-routes.md), `ars` filter, lazy images with `width`/`height`), `link_unavailable.html`, `link_not_found.html`, `too_many_requests.html` (generic Open Graph only)
- [X] T042 [P] [US3] Write `static/public/catalog.css` per [research.md §10](research.md): mobile-first card grid, muted style and "No disponible" label for unavailable cards, small struck-through base price, larger final price, discount badge, readable without JavaScript

**Checkpoint**: T034–T037 pass; the US3 manual scenarios in quickstart.md work (WhatsApp preview is checked after deploy)

---

## Phase 6: Polish, Deployment & Cross-Cutting Concerns

**Purpose**: Production image, Railway deploy, backups, docs and final validation

- [X] T043 [P] Write `Dockerfile` per [research.md §4](research.md) and [§17](research.md): `python:3.14-slim`, install from `uv.lock` with `uv sync --frozen --no-dev`, copy the Litestream 0.5.21 binary, run `collectstatic`, run as a non-root user, expose port 8000
- [X] T044 [P] Write `litestream.yml` replicating `DATA_DIR/db.sqlite3` to the S3-compatible replica configured by `LITESTREAM_REPLICA_URL` and credential environment variables ([research.md §5](research.md))
- [X] T045 Write `docker-entrypoint.sh`: restore the database from the replica when the DB file is missing and a replica exists; run `migrate` and `createcachetable`; if `LITESTREAM_REPLICA_URL` is empty, log a loud warning when `DEBUG` is false and start gunicorn directly, otherwise start `litestream replicate -exec` with gunicorn (`gthread`, 2 workers × 4 threads) per [research.md §5–6](research.md)
- [X] T046 [P] Write `railway.json`: Dockerfile builder, health check path `/healthz`, restart policy on failure; document the `/data` volume mount in a comment in `.env.example`, and document in `.env.example` that `ALLOWED_HOSTS` MUST include the host Railway's health checker sends (per current Railway docs, `healthcheck.railway.app`; confirm in T051)
- [X] T047 [P] Create `CLAUDE.md` at the repository root with run/test commands, the source layout from plan.md, and a pointer to `.specify/memory/constitution.md` as the governing rules (the constitution's Governance section names this file)
- [X] T048 [P] Rewrite `README.md`: what the app does, local setup (link to quickstart.md), environment variables (link to `.env.example`), deploy and restore summary
- [X] T049 Run `uv run python manage.py check --deploy` with production-like environment values and fix every warning in `config/settings.py`
- [ ] T050 Measure the performance targets from [plan.md § Technical Context](plan.md) (link with 100 products ≤ 300 ms p95, cover rendition ≤ 150 KB, container under 512 MB via `docker stats`) and record the results in `specs/001-wholesale-catalog-mvp/quickstart.md`
- [X] T051 Deploy to Railway following [quickstart.md § Deploy to Railway](quickstart.md); before sharing any link, log `REMOTE_ADDR` and `X-Forwarded-For` for a few requests from two different networks, confirm the value of `TRUSTED_PROXY_HOPS` that yields the real client IP, and record it in `specs/001-wholesale-catalog-mvp/research.md` §7; then confirm Litestream works with the chosen bucket and enable scheduled volume backups (the two open items in [research.md §5](research.md)), then run the restore drill and record timings and gaps in `specs/001-wholesale-catalog-mvp/quickstart.md`
- [ ] T052 Run every manual scenario in [quickstart.md](quickstart.md) (US1–US3, including the WhatsApp preview on the deployed URL) and the full `uv run pytest` suite; record the date, results and any failure (as a follow-up item) in a "Validation log" section at the end of `specs/001-wholesale-catalog-mvp/quickstart.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies. T001 → T002 → T004 → T005 in order; T003 is parallel
- **Foundational (Phase 2)**: depends on Setup. Blocks all user stories
- **User Stories (Phases 3–5)**: each depends only on Foundational
- **Polish (Phase 6)**: T043–T048 can start once Foundational is done; T049–T052 need all stories

### User Story Dependencies

- **US1 (P1)**: after Foundational. No dependency on other stories
- **US2 (P2)**: after Foundational. Uses the `Product` model (Foundational), not the US1 admin; T030 edits `catalog/admin.py`, so run it after T026–T027 if both stories are in progress
- **US3 (P3)**: after Foundational. Tests create links with fixtures, so it doesn't need US2's admin. Images are optional on the page, so it doesn't need US1's rendition code (T037 writes rendition files directly)

### Within Each Phase

- Tests first, and they MUST fail before implementation
- Models → domain helpers (pricing, codes, images) → admin/views → templates
- Tasks touching the same file run in ID order: `config/settings.py` (T004 → T018 → T019 → T049), `catalog/models.py` (T013 → T014 → T025), `catalog/admin.py` (T019 → T026 → T027 → T030), `links/admin.py` (T031 → T032 → T033), `links/views.py` (T020 → T039 → T040)

### Parallel Opportunities

- Setup: T003 alongside T002/T004
- Foundational: tests T006–T009 together; then T010, T011, T012 together; T013–T015 touch different files across apps (T013 → T014 share a file)
- US1: T021, T022, T023 together
- US2: T028, T029 together
- US3: T034–T037 together; T041 and T042 together, in parallel with T038–T040
- Polish: T043, T044, T046, T047, T048 together
- With two people, US1 and US3 can run fully in parallel after Foundational

---

## Parallel Example: User Story 3

```bash
# Tests first, all at once:
Task: "Integration tests for the public link page in tests/integration/test_public_link.py"
Task: "Integration tests for URL resolution in tests/integration/test_link_urls.py"
Task: "Integration tests for the failed-lookup limiter in tests/integration/test_ratelimit.py"
Task: "Integration tests for rendition serving in tests/integration/test_media_view.py"

# Then templates and CSS in parallel with the view code:
Task: "Public templates in links/templates/links/"
Task: "static/public/catalog.css"
```

---

## Implementation Strategy

### MVP First (User Story 1 only)

1. Phase 1 Setup → Phase 2 Foundational
2. Phase 3 (US1): admins can manage the whole catalog
3. **Stop and validate** with the US1 scenarios. This replaces keeping the price list in a spreadsheet, but doesn't send anything to clients yet

### Incremental Delivery

1. Setup + Foundational → foundation ready
2. US1 → catalog management (internal value)
3. US2 → links can be built and managed
4. US3 → links can be sent to clients. **This is the first release that delivers the commercial workflow**, so deploy (Phase 6, T043–T046, T051) right after it
5. Finish Phase 6 polish and the full validation

### Practical note

US2 without US3 produces links nobody can open, and US3 without US2 has no way to create links
outside tests. Treat **US1 → US2 → US3 → deploy** as the path to the first client-facing release.

---

## Notes

- Constrained fields cite `data-model.md` as `Entity.field`; the data model is the source of truth for their rules
- Commit after each task or logical group, using Conventional Commits (constitution: Development Workflow)
- Stop at any checkpoint to validate a story on its own
- Imports (Excel/PDF), the WhatsApp cart and multi-currency conversion are out of scope (spec)
