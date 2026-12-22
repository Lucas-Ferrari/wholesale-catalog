---

description: "Task list for Factories (Fábricas) & Client Dark Mode"
---

# Tasks: Factories (Fábricas) & Client Dark Mode

**Input**: Design documents from `/specs/002-fabricas-modo-oscuro/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Included. Constitution principle V and the test plan in
[quickstart.md § Automated tests](quickstart.md#automated-tests-constitution-v) require them. Test
tasks come before the code they cover and MUST fail before it is implemented.

**Organization**: The Factory model, `Product.factory` and the three migrations are Foundational,
because every story depends on them and removing `Product.brand` breaks existing admin, seed and
test code that must be fixed in the same phase. After that, each story is independently testable:
US2 (hidden from clients) and US4 (dark mode) don't need any US1/US3 admin screen.

**MANUAL tasks**: tasks marked **MANUAL (user-run)** touch production (Railway, the backup bucket,
real phones). An agent MUST NOT execute them; it may only prepare or check documentation for them.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on unfinished tasks)
- **[Story]**: User story from spec.md (US1–US4)
- Paths are relative to the repository root and follow [plan.md § Source Code](plan.md)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Confirm the baseline before changing the schema. No new dependency (research §1).

- [X] T001 Run `uv sync` and `uv run pytest` on branch `002-fabricas-modo-oscuro` and confirm the 001 suite is green before any change; run `uv run python manage.py makemigrations --check --dry-run` and confirm `catalog` and `links` report no pending changes (baseline for `catalog/migrations/0001_initial.py`)

**Checkpoint**: green baseline, no pending migrations

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Factory model, `Product.factory`, migrations 0002–0004 with tests, and the minimal
edits that keep the project booting once `Product.brand` is gone.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

### Tests for the foundation (write first, must fail)

- [X] T002 [P] Write unit tests for the factory key and model rules in `tests/unit/test_factory.py`, building objects directly with `Factory`/`Product` (the `make_factory`/updated `make_product` fixtures only arrive in T010): `factory_key()` trims, NFKC-normalizes and casefolds (`"ÑANDÚ"` == `"ñandú "`, precomposed vs decomposed `"á"`, `"ß"` → `"ss"`); saving trims `name` and sets `name_key`; `Factory.clean()` on `"calzados sur "` when `"Calzados Sur"` exists raises `ValidationError` on `name` with exactly "Ya existe una fábrica con ese nombre."; editing a factory without renaming is not a duplicate of itself; a direct duplicate insert raises `IntegrityError`; `full_clean()` accepts a 120-char name and rejects a 121-char name and a blank one; deleting a factory that has an active, a paused or only a `deleted` product raises `ProtectedError`; an empty factory deletes; a product without factory can't be saved; `str(product)` is `"{name} ({factory name})"` (per [data-model.md](data-model.md) `Factory.name`, `Factory.name_key`, `Product.factory`, `Product.__str__`)
- [X] T003 [P] Write migration tests in `tests/unit/test_factory_migration.py` (self-contained: rows are created through the historical models from the migration state, never through `tests/conftest.py` fixtures) using Django's `MigrationExecutor` with `@pytest.mark.django_db(transaction=True)` and a fixture finalizer that migrates forward to the latest migrations: migrate to `catalog 0001`, create products via historical models (spellings `Calzados Sur`×2 + `calzados sur`; ` pampa` created before `Pampa`; a whitespace-only brand; products in all three statuses; a ProductImage, a ClientLink and LinkItems), migrate to `0004` and assert the worked example and post-conditions of [data-model.md § Migration](data-model.md) (factory names "Calzados Sur", "pampa", "Sin fábrica"; zero products without factory; counts of products, images, links, items unchanged; `base_price`, `status`, `updated_at` unchanged); then migrate back to `0001` on the non-empty table and assert it succeeds and `brand` equals the factory names; also unit-test the migration's pure grouping function imported with `importlib` (tie → earliest by `created_at`, then `id`)

### Implementation for the foundation

- [X] T004 Add `factory_key(name)` and the `Factory` model to `catalog/models.py` per [data-model.md](data-model.md) `Factory.name`, `Factory.name_key`, `Factory.contact`, `Factory.notes`, `Factory.created_at`, `Factory.updated_at` (Meta, `__str__`, `clean()` duplicate check with the exact message, `save()` trimming/key) and [research.md §2](research.md); replace `Product.brand` with `Product.factory` per [data-model.md](data-model.md) `Product.factory` (PROTECT, `related_name="products"`, `db_index=False`), set `Product.Meta.ordering = ["name"]`, swap the index to `product_factory_name_idx` (`factory`, `name`) and update `Product.__str__` (data-model.md § Product changed)
- [X] T005 Write `catalog/migrations/0002_factory.py` by hand. Migrations 0002/0003/0004 are **hand-split** (one auto-generated migration would combine schema and data steps); T007's `makemigrations --check` is the guard that the three together match the models. 0002 contains: `CreateModel(Factory)` exactly per [data-model.md](data-model.md) `Factory.name`, `Factory.name_key` (`TextField(unique=True, editable=False)`), `Factory.contact`, `Factory.notes`, `Factory.created_at`, `Factory.updated_at` and the Factory Meta (`ordering = ["name_key"]`, `verbose_name = "fábrica"`, `verbose_name_plural = "fábricas"`); and `AddField(Product.factory, null=True, on_delete=PROTECT, related_name="products", db_index=False)` per [data-model.md](data-model.md) `Product.factory` and [research.md §5](research.md)
- [X] T006 Write `catalog/migrations/0003_backfill_factories.py`: `RunPython(forward, reverse)` with its own copy of the normalization and a pure grouping function, implementing the backfill algorithm and reverse of [data-model.md § Migration](data-model.md) (queryset `update()` per group so `updated_at` is untouched; final assertion that no product lacks a factory) (depends on T005)
- [X] T007 Write `catalog/migrations/0004_product_factory_required.py` with operations in the order of [research.md §5](research.md): `RemoveIndex(product_brand_name_idx)`, `AlterModelOptions(ordering=["name"])`, `AlterField(brand, CharField(120, default=""))`, `RemoveField(brand)`, `AlterField(factory, null=False)`, `AddIndex(product_factory_name_idx)`; then confirm `uv run python manage.py makemigrations --check --dry-run` reports no changes (depends on T004, T006)
- [X] T008 Minimal admin fix so the project boots without `brand` in `catalog/admin.py`: replace `brand` with `factory` in `ProductAdmin.list_display`, `list_filter`, `fieldsets`; `search_fields = ["name", "sku", "factory__name"]`; `ordering = ["factory__name_key", "name"]`; `get_queryset()` adds `select_related("factory")`; register a minimal `FactoryAdmin` (`search_fields = ["name"]`, `ordering = ["name_key"]`) (full US1 behavior comes later)
- [X] T009 [P] Update `links/admin.py` so product labels don't cause N+1 queries: `LinkItemInline.get_queryset()` → `select_related("product__factory", "link")` and `LinkItemForm`'s product queryset → `.select_related("factory")` ([research.md §4, §10](research.md))
- [X] T010 [P] Update fixtures in `tests/conftest.py`: add a `make_factory` fixture (`make_factory(name=..., contact=..., notes=...)`) that does `Factory.objects.get_or_create(name_key=factory_key(name), defaults={...})`, so calling it twice with the same name (or with case/space variants) returns the same factory instead of hitting the `name_key` unique constraint; make `make_product` use `factory=` instead of `brand=`: an explicit `factory=` override is used as-is, otherwise it gets-or-creates the default factory "Fábrica Sur" the same way (several products per test must not raise `IntegrityError`); fix `tests/integration/test_product_admin.py` POST data (`"brand"` → `"factory": <pk>`) and any other test that references `brand`
- [X] T011 [P] Update `catalog/management/commands/seed_demo.py` per [research.md §15](research.md): create the 5 demo factories with `get_or_create` on `name_key` (contact "Demo · 11 5555-0000", notes "Fábrica de demostración"), pass `factory=` instead of `brand=`, keep `--reset` behavior (demo factories are kept)
- [X] T012 Run `uv run pytest` (T002, T003 and the whole 001 suite green) and `uv run python manage.py check`; then, if `data/db.sqlite3` exists, back it up first with `cp data/db.sqlite3 data/db.pre-002.sqlite3` (0003 rewrites data; constitution), and only then run `uv run --env-file .env python manage.py migrate` and `seed_demo` on the local DB to confirm both work end to end

**Checkpoint**: schema migrated, every product has a factory, 001 behavior unchanged, demo data works

---

## Phase 3: User Story 1 - Register factories and assign each product to one (Priority: P1) 🎯 MVP

**Goal**: Factories are managed in the admin, picked (and created) from the product form, and
used to filter, search and sort the product list and the link product picker.

**Independent Test**: create a factory, create a product choosing it, create another factory from
the product form's "+" popup, filter/search the product list by factory, try a duplicate name and
deleting a factory with products ([quickstart.md § US1](quickstart.md)).

### Tests for User Story 1 (write first, must fail)

- [X] T013 [P] [US1] Write `tests/integration/test_factory_admin.py` (US1 part) per [contracts/admin.md § Factories](contracts/admin.md): list shows name, contact and product count (count excludes deleted products), ordered case-insensitively; search by name; add form creates a factory; `"calzados sur "` next to `"Calzados Sur"` shows "Ya existe una fábrica con ese nombre." on the name field; single delete and bulk "delete selected" of a factory with any product (including only a deleted one) show the protected-objects page and delete nothing; an empty factory is deleted; POST to the add view with `_popup=1` returns the popup response containing the new factory's pk and name
- [X] T014 [P] [US1] Extend `tests/integration/test_product_admin.py` per [contracts/admin.md § Products](contracts/admin.md): add form without factory → "Este campo es obligatorio."; the factory field renders as autocomplete with the add-related link; changelist shows the factory column, filters by factory (`?factory__id__exact=<pk>`), finds products by factory name search, sorts by `factory__name_key`; changelist query count does not grow with the number of rows
- [X] T015 [P] [US1] Extend `tests/integration/test_link_admin.py`: the product autocomplete (`/admin/autocomplete/?app_label=links&model_name=linkitem&field_name=product&term=<factory name>`) returns that factory's active and paused products but not deleted ones, with labels `"{name} ({factory})"`; and the client link change page's query count does not grow with the number of link items (guards the `select_related("product__factory", "link")` fix from T009)

### Implementation for User Story 1

- [X] T016 [US1] Complete `FactoryAdmin` in `catalog/admin.py` per [contracts/admin.md § Factories](contracts/admin.md) and [research.md §10](research.md): `list_display = ["name", "contact", "product_count"]` with `product_count` annotated as non-deleted products ([data-model.md](data-model.md) `Factory.product_count`), `search_fields = ["name"]`, `ordering = ["name_key"]`, fields `name`, `contact`, `notes` ([data-model.md](data-model.md) `Factory.name`, `Factory.contact`, `Factory.notes`)
- [X] T017 [US1] Finish `ProductAdmin` in `catalog/admin.py`: `autocomplete_fields = ["factory"]`, `list_select_related = ["factory"]`, `list_filter = [StatusFilter, ("factory", RelatedDropdownFilter), "category"]` (`unfold.contrib.filters.admin.RelatedDropdownFilter`), a factory column sortable by `factory__name_key`, fieldset with `factory` in place of `brand` ([data-model.md](data-model.md) `Product.factory`); keep the existing link-picker restriction in `get_search_results` (depends on T016)
- [X] T018 [US1] Run `uv run pytest tests/integration/test_factory_admin.py tests/integration/test_product_admin.py tests/integration/test_link_admin.py` and do [quickstart.md § US1](quickstart.md) steps 1–6 locally with `runserver` (step 4 checks the popup selects the new factory, which is client-side JS)

**Checkpoint**: US1 fully functional and testable on its own

---

## Phase 4: User Story 2 - Keep the factory hidden from clients (Priority: P1)

**Goal**: No public page or response contains a factory's name, contact or notes, and the brand
line disappears from client cards.

**Independent Test**: open any client link, read the page, its source and the link preview; no
factory data anywhere ([quickstart.md § US2](quickstart.md)).

### Tests for User Story 2 (write first, must fail)

- [X] T019 [US2] Write `tests/integration/test_public_factory_leak.py` per [research.md §7](research.md) and [contracts/public-routes.md § Factory never exposed](contracts/public-routes.md): a sentinel factory (name, contact, notes found nowhere else) with an available product having a cover image (`make_image_file`, `tmp_media`) and every optional text field filled (SKU, size curve, colors, category, description, min. quantity), plus a paused product, in a link; for 200 active, 301 non-canonical, 410 deactivated, 410 expired, 404 unknown code, 429 rate-limited, a generic 404 path, `GET /media/r/<cover 480 rendition>` (200) and `GET /healthz` (200), assert the sentinels (case-insensitive) are absent from the decoded body and every header value, and that `CaptureQueriesContext` records no SQL mentioning `catalog_factory` (for the binary rendition, check headers and SQL only); on the 200 page assert there is no `card__brand`, the `<img alt>` equals the product name, and `og:title`, `og:description`, `og:url`, `og:image` are present with no sentinel in their `content`

### Implementation for User Story 2

- [X] T020 [P] [US2] Remove the brand line (`<p class="card__brand">…`) from `links/templates/links/link_detail.html` so the card shows the name only ([contracts/public-routes.md](contracts/public-routes.md)); leave `links/views.py::_cards()` with `select_related("product")` only (no `product__factory`)
- [X] T021 [P] [US2] Remove the `.card__brand` rule from `static/public/catalog.css`
- [X] T022 [US2] Run `uv run pytest tests/integration/test_public_factory_leak.py tests/integration/test_public_link.py` and do [quickstart.md § US2](quickstart.md) steps 1–3 locally (WhatsApp preview part is in T047)

**Checkpoint**: US1 and US2 both work independently

---

## Phase 5: User Story 3 - Add many products to a factory at once (Priority: P2)

**Goal**: A product table on the factory page creates/edits many products in one save, and an
"Asignar fábrica" action moves many products to one factory with a confirmation page.

**Independent Test**: add 10 products from a factory page in one save; move 5 products of another
factory with "Asignar fábrica"; cancel once ([quickstart.md § US3](quickstart.md)).

### Tests for User Story 3 (write first, must fail)

- [X] T023 [P] [US3] Add inline tests to `tests/integration/test_factory_admin.py` per [contracts/admin.md § Products inline](contracts/admin.md) and [research.md §8](research.md): 10 valid rows in one POST → 10 products with `status=active`, `currency=ARS`, this factory, no images; 1 valid row + 1 with `base_price=0` (and one with empty price) → nothing saved, row error "El precio debe ser mayor a 0." / required, typed values re-rendered; existing non-deleted products listed and deleted ones not; 3 empty extra rows; the inline heading is "Productos de esta fábrica" and the inline formset's add-row text (in its `data-inline-formset` JSON) is "Agregar otro/a Producto" (Django es-AR, `verbose_name` capitalized); no delete checkbox; each existing row links to the product change page; with > 50 products the inline is paginated and a save POST stays under 1,000 fields
- [X] T024 [P] [US3] Write `tests/integration/test_assign_factory.py` per [contracts/admin.md § "Asignar fábrica" action](contracts/admin.md) and [research.md §9](research.md): first POST renders the intermediate page listing the selection; the rendered confirmation form has `action=assign_factory`, `post=yes`, ≥ 1 `_selected_action`, no `index` field, and posts to the changelist URL with its querystring; confirm → all selected moved, success message with the changed count and "ya estaban en esa fábrica." count for products already there; `base_price`, `status`, images and link items unchanged; a deleted product stays `deleted`; no factory chosen → field error, nothing changes; not confirming (cancel link) → nothing changes; `select_across=1` + one `_selected_action` on a filtered list moves exactly the filtered products; `select_across=1` with **no** `_selected_action` is a silent no-op: nothing changes and no warning or success message is shown

### Implementation for User Story 3

- [X] T025 [US3] Add `FactoryProductInline(unfold.admin.TabularInline)` to `catalog/admin.py` and attach it to `FactoryAdmin` per [research.md §8](research.md): `model = Product`, `fk_name = "factory"`, fields `name`, `base_price`, `sku`, `size_curve`, `colors` plus a read-only status label ([data-model.md](data-model.md) `Product.factory`; other Product fields unchanged from 001 data-model.md `Product.name`, `Product.base_price`, `Product.sku`, `Product.size_curve`, `Product.colors`), `get_queryset()` → `not_deleted().order_by("name")`, `extra = 3`, `per_page = 50`, `can_delete = False`, `show_change_link = True`, `verbose_name = "producto"`, `verbose_name_plural = "Productos de esta fábrica"` (heading per [contracts/admin.md](contracts/admin.md); the add-row button then reads "Agregar otro/a Producto"); new rows rely on model defaults for `status`/`currency`
- [X] T026 [US3] Add `AssignFactoryForm` (required `ModelChoiceField` over `Factory` ordered by `name_key`, Unfold select widget) and the `assign_factory` action ("Asignar fábrica") to `ProductAdmin` in `catalog/admin.py` per [research.md §9](research.md): no `post` → render the intermediate page; `post` + valid form → `queryset.exclude(factory=target).update(factory=target, updated_at=now())`, success and "ya estaban" messages per [contracts/admin.md](contracts/admin.md), return `None`; invalid form → re-render with the error; keep `delete_selected` removed in `get_actions()`
- [X] T027 [US3] Create `catalog/templates/admin/catalog/product/assign_factory.html` extending `admin/base_site.html` (styled like Unfold's `delete_selected_confirmation.html`): count and list of selected products with current factory (first 50, then "y {n} más"), the form, **Asignar** submit and **Cancelar** link to the changelist with preserved filters; form posts to `request.get_full_path()` with `action`, `post=yes`, all `_selected_action` ids, `select_across` when set, and never an `index` field (depends on T026)
- [X] T028 [US3] Run `uv run pytest tests/integration/test_factory_admin.py tests/integration/test_assign_factory.py` and do [quickstart.md § US3](quickstart.md) steps 1–4 locally, timing SC-201 (< 5 min for 10 products) and SC-203 (< 30 s for 20 products)

**Checkpoint**: US1, US2 and US3 work independently

---

## Phase 6: User Story 4 - Dark mode on the client page (Priority: P3)

**Goal**: Every public page follows the device's light/dark setting (no JS needed) and offers a
toggle whose choice is remembered on the device and applied before first paint.

**Independent Test**: device dark → page dark from first paint; toggle to light, reload → stays
light; JS disabled → follows device, no toggle ([quickstart.md § US4](quickstart.md)).

### Tests for User Story 4 (write first, must fail)

- [X] T029 [P] [US4] Write `tests/integration/test_public_theme.py` per [contracts/public-routes.md § Theme](contracts/public-routes.md): for the 200, 410, 404 and 429 pages, the HTML has `<meta name="color-scheme" content="light dark">`, an inline script reading `catalog-theme` that appears **before** the stylesheet `<link>` and has no `defer`/`async`, a `<button type="button" … data-theme-toggle hidden aria-pressed=…>` with visually hidden text "Modo oscuro" and an `aria-hidden` SVG, and a `<script defer>` referencing `public/theme.js`; `static/public/theme.js` exists and is < 1.5 KB; the inline head script's content is < 200 bytes (plan.md performance goals); no new `Set-Cookie` header; headers `no-store`/`noindex`/`no-referrer` unchanged; non-GET methods still 405
- [X] T030 [P] [US4] Write `tests/unit/test_theme_css.py` per [research.md §11, §14](research.md): parse `static/public/catalog.css`, extract the light `:root` tokens, the dark tokens inside `@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) … }` and the `:root[data-theme="dark"]` tokens; assert the two dark blocks declare identical properties/values; define in the test file an **explicit pair table** (theme, foreground token, background token or composite, minimum ratio) mirroring every row of the research.md §14 tables, plus helpers that parse `#rrggbb` and `rgb(r g b / a)` values and **alpha-composite** a translucent color over its real background (e.g. unavailable card over `--color-bg`, "No disponible" pill over `--color-media` and over white) before computing WCAG 2.1 relative-luminance contrast; assert each pair meets its minimum in both themes; assert `[hidden]` forces `display: none !important`

### Implementation for User Story 4

- [X] T031 [US4] Rework `static/public/catalog.css` per [research.md §11, §14](research.md): move every hard-coded color to tokens (`--color-header`, `--color-unavailable`, `--color-tag-muted`, `--color-control`, per-theme `--shadow`), set the light values (including `--color-faint: #75716a`), add the dark block under `@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { … } }` and the identical `:root[data-theme="dark"]` block (with a "keep in sync" comment), `color-scheme` per theme, 1 px card border in dark, `.theme-toggle` styles (44×44 px, `--color-control` border, `:focus-visible` outline in `--color-text`, visually hidden label class) and `[hidden] { display: none !important; }`; never filter images by theme (001 unavailable grayscale stays)
- [X] T032 [US4] Update `links/templates/links/base_public.html` per [contracts/public-routes.md § Markup contract](contracts/public-routes.md) and [research.md §12](research.md): add `<meta name="color-scheme" content="light dark">`; add the inline head script (try/catch, applies only `"light"`/`"dark"` from `localStorage["catalog-theme"]` to `document.documentElement.dataset.theme`) **before** the stylesheet link; make the site header a flex row with the site name and the toggle button (`type="button"`, `data-theme-toggle`, `hidden`, `aria-pressed="false"`, inline SVG `aria-hidden="true"`, visually hidden "Modo oscuro"); add `<script src="{% static 'public/theme.js' %}" defer></script>`
- [X] T033 [US4] Create `static/public/theme.js` per [research.md §12](research.md) and [data-model.md § Client theme choice](data-model.md): un-hide the toggle, compute the effective theme (`data-theme` or `matchMedia("(prefers-color-scheme: dark)")`), set `aria-pressed` ("true" = dark), on click flip `data-theme` and save to `localStorage` inside try/catch (switch still applies if storage fails), update `aria-pressed`; while nothing is saved, listen to the media query `change` event to keep `aria-pressed` accurate; no network requests, no cookies; plain ES2017, no build step
- [X] T034 [US4] Run `uv run pytest tests/integration/test_public_theme.py tests/unit/test_theme_css.py` and do [quickstart.md § US4](quickstart.md) steps 1–6 and 8 locally with browser devtools emulation (dark/light, JS disabled, storage blocked, keyboard and screen reader); the real-phone WhatsApp step is T048

**Checkpoint**: all four user stories independently functional

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Docs, full verification, and the user-run deploy and production checks.

- [X] T035 [P] Update `CLAUDE.md` § Layout (`catalog/` line: add `Factory`), and § "Rules that are easy to break": factories never appear in public views/templates/responses (public code never touches `product.factory`); factory name uniqueness goes through `Factory.name_key` / `factory_key()`; public pages keep JS as progressive enhancement (inline theme script + `static/public/theme.js`, no build step). Keep it consistent with `.specify/memory/constitution.md`
- [X] T036 [P] Update `README.md`: mention factories (admin-only, never shown to clients) and client dark mode in the intro bullets, and point to `specs/002-fabricas-modo-oscuro/quickstart.md § Deploy` for the backup-gated deploy of this feature's data migration
- [X] T037 Run `uv run python manage.py makemigrations --check --dry-run` (no changes expected) and `uv run python manage.py check`
- [X] T038 Run `DEBUG=false SECRET_KEY=<random 50 chars> ALLOWED_HOSTS=example.com SECURE_SSL_REDIRECT=true SECURE_HSTS_SECONDS=3600 uv run python manage.py check --deploy` and confirm no new warnings compared with 001 (only the already-silenced `security.W021`)
- [X] T039 Run `uv run python manage.py collectstatic --noinput --dry-run` (or into a temp `STATIC_ROOT`) to confirm `public/theme.js` and `public/catalog.css` are collected by the manifest storage
- [X] T040 Run the full suite `uv run pytest` and confirm everything is green, including the 001 constitution V areas (pricing, discount bounds, link states, product lifecycle, URL resolution, rate limit, images)
- [X] T041 Review against [contracts/admin.md](contracts/admin.md) and [contracts/public-routes.md](contracts/public-routes.md): grep `links/` templates and views for `factory` (must find nothing public), confirm all new UI strings are es-AR, and tick the requirement ids FR-201–FR-216 against tests or manual tasks
- [ ] T042 **MANUAL (user-run)**: Freeze catalog edits with both admins, then record the production baseline via `railway ssh` per [quickstart.md § Deploy](quickstart.md#deploy-backup-gated-constitution-development-workflow) step 2 (`showmigrations catalog` ends at `0001`; counts of `Product`, `ProductImage`, `ClientLink`, `LinkItem`; distinct brand keys)
- [ ] T043 **MANUAL (user-run)**: Verify the off-site Litestream replica per quickstart Deploy step 3: `litestream version` = 0.5.21, `mkdir -p ./data/pre-002`, `railway run --service <web> -- …litestream restore…`, `PRAGMA integrity_check` = `ok`, counts run with the **001** code equal T042: the 001 code lives on branch `001-wholesale-catalog-mvp` (not `main`, which only has the initial commit), so `git switch 001-wholesale-catalog-mvp` for the counts, then `git switch 002-fabricas-modo-oscuro` (depends on T042)
- [ ] T044 **MANUAL (user-run)**: Rehearse the migration on a copy of the restored DB per quickstart Deploy step 4 (`./data/rehearsal`, `migrate`, SC-202 checks, factory names reviewed; optional reverse on another copy) (depends on T043)
- [ ] T045 **MANUAL (user-run)**: Right before deploy, per quickstart Deploy step 5: Railway manual volume backup listed as completed (primary rollback source; stop if refused), on-volume copy to `/data/backups/pre-002-YYYYMMDD.sqlite3`, note the current `LITESTREAM_REPLICA_URL` path (not credentials) (depends on T044)
- [ ] T046 **MANUAL (user-run)**: Deploy (merge to `main`) and run the post-deploy checks of quickstart Deploy steps 6–8 (three migrations in logs, counts equal T042, factory count = distinct brand keys, `showmigrations` ends at `0004`, one client link 200 without brand line); lift the freeze; delete `./data/pre-002` and `./data/rehearsal`; if anything fails, follow the quickstart **Rollback** section (Railway volume backup restore + fresh replica path; the custom-start-command path is UNVERIFIED) (depends on T045)
- [ ] T047 **MANUAL (user-run)**: On Railway, paste a client link into WhatsApp and confirm the preview (title, description, image) shows no factory data; `curl -s <link> | grep -i "<factory name>"` finds nothing ([quickstart.md § US2](quickstart.md) step 3) (depends on T046)
- [ ] T048 **MANUAL (user-run)**: Real phones, [quickstart.md § US4](quickstart.md) steps 1 and 7: dark device → no light flash on first paint (SC-205); open a link from the WhatsApp in-app browser (iPhone and Android if available), toggle, close and reopen from WhatsApp, and record in `specs/002-fabricas-modo-oscuro/quickstart.md` whether the choice persisted (depends on T046)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: none
- **Foundational (Phase 2)**: depends on Setup; BLOCKS all stories (schema change breaks `brand` users)
- **US1 (Phase 3)**, **US2 (Phase 4)**, **US4 (Phase 6)**: depend only on Foundational
- **US3 (Phase 5)**: depends on Foundational; its tasks edit `catalog/admin.py` after US1's T016/T017 (same file, and the inline attaches to the completed `FactoryAdmin`), so run it after US1
- **Polish (Phase 7)**: T035–T041 after the desired stories; T042–T048 are user-run, strictly sequential, and only after T040 is green

### User Story Dependencies

- **US1 (P1)**: after Foundational; independent
- **US2 (P1)**: after Foundational; independent of US1 (tests create factories and links directly)
- **US3 (P2)**: after US1 (shares `catalog/admin.py`, extends `FactoryAdmin`); independently testable
- **US4 (P3)**: after Foundational; independent (touches only public template, CSS and JS). T021 (US2) and T031 (US4) both edit `static/public/catalog.css`: don't run them concurrently

### Within Each Phase

- Tests first, and they must fail before the implementation task
- Foundational: T004 → T005 → T006 → T007 (model before migrations, migrations in order); T008–T011 after T004
- `catalog/admin.py` tasks (T008, T016, T017, T025, T026) are sequential
- Run the story's verification task last

### Parallel Opportunities

- Foundational: T002 ∥ T003; after T004: T009 ∥ T010 ∥ T011
- US1: T013 ∥ T014 ∥ T015
- US2: T020 ∥ T021
- US3: T023 ∥ T024
- US4: T029 ∥ T030
- Across stories after Foundational: US1, US2 and US4 can proceed in parallel (mind the shared CSS file between T021 and T031)
- Polish: T035 ∥ T036

---

## Parallel Example: User Story 1

```bash
# Tests for US1 together:
Task: "Write tests/integration/test_factory_admin.py (US1 part)"
Task: "Extend tests/integration/test_product_admin.py (factory column/filter/search/autocomplete)"
Task: "Extend tests/integration/test_link_admin.py (picker matches factory name)"
```

## Parallel Example: User Story 2

```bash
Task: "Remove the brand line from links/templates/links/link_detail.html"
Task: "Remove .card__brand from static/public/catalog.css"
```

## Parallel Example: User Story 3

```bash
Task: "Inline tests in tests/integration/test_factory_admin.py"
Task: "Action tests in tests/integration/test_assign_factory.py"
```

## Parallel Example: User Story 4

```bash
Task: "Markup tests in tests/integration/test_public_theme.py"
Task: "Token and contrast tests in tests/unit/test_theme_css.py"
```

---

## Implementation Strategy

### MVP First (Foundational + US1 + US2)

The schema change already removes the free-text brand, so US1 (factories usable in the admin) and
US2 (closing the existing leak of the brand line on client cards) ship together as the MVP:

1. Phase 1 Setup → Phase 2 Foundational
2. Phase 3 US1 → validate
3. Phase 4 US2 → validate (the brand leak is closed)
4. Polish T035–T041, then the user-run deploy T042–T047

### Incremental Delivery

1. Foundational + US1 + US2 → deploy (backup-gated, T042–T047)
2. US3 (bulk entry) → deploy (no data migration; normal deploy)
3. US4 (dark mode) → deploy (no data migration) → T048 on real phones

If everything ships in one deploy, run T042–T048 once at the end.

---

## Notes

- [P] = different files, no dependency on unfinished tasks
- Never execute MANUAL (user-run) tasks as an agent: they touch production data, backups and
  real devices
- Conventional Commits; commit after each task or logical group (the orchestrator commits)
- Money stays `Decimal`; no price is stored on links; public routes stay GET/HEAD only
