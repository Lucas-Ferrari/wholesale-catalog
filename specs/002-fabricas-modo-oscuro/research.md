# Research: Factories (Fábricas) & Client Dark Mode

Phase 0 output for [plan.md](plan.md). Format per decision: Decision / Rationale / Alternatives.
Requirement ids refer to [spec.md](spec.md). Facts about the existing code were checked against
the repository on 2026-12-17.

## 1. Versions and dependencies

- **Decision**: no new dependency. Same pinned stack as 001 (Django 6.1.4, django-unfold 0.112.0,
  pytest 9.2, pytest-django 4.14, Python 3.14.11). Features used and verified in the installed
  packages:
  - Unfold `TabularInline.per_page` (paginated inlines; `unfold/admin/base.py`,
    `PaginationInlineFormSet` in `unfold/forms.py`, page key `?<prefix>-page=N`).
  - `unfold.contrib.filters.admin.RelatedDropdownFilter` (already in `INSTALLED_APPS`).
  - Django admin `changeform_view` wraps POSTs in `transaction.atomic()`
    (`django/contrib/admin/options.py`), and the SQLite backend honors
    `OPTIONS["transaction_mode"] = "IMMEDIATE"` (already set in `config/settings.py`).
  - Django 6.1: `CheckConstraint(condition=...)`, `ModelAdmin.get_actions(request,
    action_location=...)`, constraint/validator messages are %-formatted (escape `%` as `%%`; none
    of the new messages contains `%`).
- **Rationale**: constitution "prefer Django built-ins"; every need is covered.
- **Alternatives considered**: `django-test-migrations` (nicer migration tests, but a dependency
  for three tests; `MigrationExecutor` is enough); `django-import-export` (out of scope).

## 2. Case-insensitive unique factory name on SQLite (FR-201)

- **Decision**: store a normalized key next to the display name.
  - `name` = `CharField(120)`, trimmed (the admin form already strips; `Factory.clean()` and
    `save()` strip again so non-form writes are covered).
  - `name_key` = `TextField(unique=True, editable=False)` (the `UNIQUE` creates the index), computed in
    `save()` and `clean()` by one helper `factory_key(name) = unicodedata.normalize("NFKC",
    name.strip()).casefold()`.
  - `Factory.clean()` raises `ValidationError({"name": "Ya existe una fábrica con ese nombre."})`
    when another row has the same key. `validate_unique()` can't do it because `name_key` isn't a
    form field (Django excludes non-form fields from unique/constraint validation).
  - The DB `UNIQUE` on `name_key` is the last line of defense.
  - Internal whitespace is **not** collapsed (spec only says case and surrounding spaces).
  - Max 120 chars is enforced by the form field (Django's built-in, localized max-length
    message, which states the limit and the typed length). `name_key` is a `TextField` (no
    length bound) because normalization can lengthen text a lot: casefold expands up to 3× (`ß` →
    `ss`) and NFKC can expand a single character to up to 18 (U+FDFA), so a 120-char name has no
    safe small bound (worst case 2,160+). SQLite doesn't enforce `VARCHAR` lengths anyway, and
    Django wouldn't validate `max_length` on a non-form field, so a `CharField(255)` would only
    give a false sense of a limit.
- **Rationale**: SQLite's built-in `lower()` and `LIKE`/`iexact` fold **ASCII only**, so
  `UniqueConstraint(Lower("name"))` or `name__iexact` would accept "ÑANDÚ" next to "ñandú".
  Python's `casefold()` + NFKC is the standard caseless-matching recipe and also merges
  precomposed/decomposed accents (iOS vs macOS keyboards). Factory ordering uses `name_key`,
  which also gives case-insensitive alphabetical order for free.
- **Alternatives considered**:
  - `UniqueConstraint(Lower("name"), violation_error_message=...)`: simplest, ASCII-only on
    SQLite. Rejected for Spanish names.
  - `db_collation="NOCASE"`: also ASCII-only.
  - Loading the ICU extension: native extension in the image; overkill.
  - `GeneratedField(Lower(...))`: same ASCII limitation.

## 3. Two admins creating the same name at once (spec edge case)

- **Decision**: rely on the existing transaction setup; no extra code. A POST to the factory
  add/change view (including the product form's "+" popup, which uses the same view) runs inside
  `transaction.atomic()`, and with `transaction_mode=IMMEDIATE` SQLite starts it with
  `BEGIN IMMEDIATE`, taking the write lock **before** form validation. The second request waits
  (`busy_timeout=5000`), then its `clean()` sees the committed row and shows the normal duplicate
  error. The `UNIQUE` index still guarantees one winner if some future path skips validation.
- **Rationale**: matches the spec ("only one succeeds; the other gets the duplicate-name error")
  without catching `IntegrityError` in admin code.
- **Alternatives considered**: catching `IntegrityError` in `save_model` (can't render a form
  error at that point); a retry loop (unnecessary given serialized writes).

## 4. Product ↔ Factory relation (FR-202, FR-206)

- **Decision**:
  - `Product.factory = ForeignKey(Factory, on_delete=PROTECT, related_name="products",
    verbose_name="fábrica", db_index=False)`, required. `db_index=False` because the composite
    index `product_factory_name_idx (factory_id, name)` already has `factory_id` as its leading
    column, so it serves every lookup by factory (filter, PROTECT check, inline); the automatic
    single-column FK index would be a redundant duplicate.
  - Deleting a factory with products in **any** status (deleted products are still rows) raises
    `ProtectedError`; the admin's built-in delete confirmation (single and bulk) shows its
    "would require deleting the following protected related objects" page listing the products,
    which is the "explains that it still has products" message (FR-206). Empty factories delete
    normally.
  - `Product.Meta.ordering` becomes `["name"]` (was `["brand", "name"]`). Admin ordering is set
    explicitly to `["factory__name_key", "name"]` on `ProductAdmin` (`name_key` gives a
    case-insensitive, Unicode-aware sort; `factory__name` would sort "pampa" after "Zeta" because
    SQLite's default collation is binary). Ordering across a relation in
    `Meta.ordering` would add a join to the factory table in every default product query,
    including public ones (see §7).
  - Index `product_brand_name_idx (brand, name)` is replaced by `product_factory_name_idx
    (factory, name)`, which serves the factory page inline (filter by factory, order by name).
  - `Product.__str__` becomes `"{name} ({factory.name})"`, keeping today's admin behavior (the
    LinkItem autocomplete shows the brand next to the name, which helps distinguish models with
    the same name). Every admin queryset that renders product labels uses
    `select_related("factory")` to avoid N+1. Public templates never render `{{ product }}`;
    the leak test (§7) guards this.
  - `LinkItem.__str__` is `"{product} en {link}"` (`links/models.py`), so it now also touches
    `product.factory` and `link`. Where LinkItem strings are rendered in the admin, querysets use
    `select_related("product__factory", "link")`: `LinkItemInline.get_queryset` (tabular inline
    shows each existing row's `str()`), and the admin's ClientLink delete confirmation, which lists
    the cascaded items (accepted as-is: deleting a client link is rare and lists ≤ ~100 items; if
    it matters, override `ClientLinkAdmin.get_deleted_objects` to prefetch). LinkItem has no
    ModelAdmin of its own, so there is no LinkItem changelist to optimize.
- **Alternatives considered**: `SET_NULL` (violates FR-202); `CASCADE` (would physically delete
  products, violates 001 FR-002); `__str__` = name only (safer by default but makes the link
  picker worse; the structural "no factory SQL in public requests" test gives the same safety).

## 5. Migration sequence (FR-204, SC-202)

- **Decision**: three migrations in `catalog`, applied in one `migrate` run:
  1. `0002_factory`: `CreateModel(Factory)`; `AddField(Product.factory, null=True, PROTECT, db_index=False)`.
  2. `0003_backfill_factories`: `RunPython(forward, reverse)`, atomic.
     - Forward: read `(id, brand, created_at)` of **all** products (any status), group by
       `factory_key(brand)`; per group, name = most frequent trimmed spelling, ties broken by the
       spelling of the earliest product (`created_at`, then `id`); empty/whitespace-only brand →
       group "Sin fábrica" (merges with an existing "Sin fábrica" brand if any). Create factories,
       then `Product.objects.filter(pk__in=ids).update(factory=f)` per group. `update()` does not
       touch `updated_at` (`auto_now` only fires on `save()`), so no other product column
       changes. Ends with an assertion that no product has `factory_id IS NULL`.
     - Reverse: `brand = factory.name` for every product (via a subquery update). Lossy only for
       spelling variants merged into one factory (documented; real rollback = restore, §6).
     - The grouping logic is a **pure function inside the migration module** (its own copy of the
       normalization, not imported from `catalog.models`), so later model changes can't alter
       history. Tests import it through `importlib`.
     - Migration tests (`MigrationExecutor`, migrate to `0001`, insert rows through historical
       models, migrate to `0004`/back) MUST use `@pytest.mark.django_db(transaction=True)`
       (schema changes on SQLite can't run inside the test's wrapping transaction) and MUST
       migrate forward to the latest migrations at teardown (fixture finalizer), otherwise later
       tests run against an old schema.
  3. `0004_product_factory_required`, operations in this order:
     `RemoveIndex(product_brand_name_idx)`; `AlterModelOptions(ordering=["name"])`;
     **`AlterField(brand, CharField(120, default=""))`**; `RemoveField(brand)`;
     `AlterField(factory, null=False)`; `AddIndex(product_factory_name_idx)`.
     On SQLite Django rebuilds the table (copy + rename) inside the migration's transaction;
     values of all other columns are copied unchanged. If any `factory_id` were NULL the copy
     fails and the transaction rolls back.
     - Why the `AlterField(brand, default="")` before `RemoveField`: reversing `RemoveField`
       re-adds the field **as it was in the migration state just before removal**. Without a
       default, that is a `NOT NULL` `CharField` with no default, and re-adding it to a non-empty
       table raises `IntegrityError`, so `migrate catalog 0001` would fail. With the default in
       state, the reverse adds `brand` filled with `""`, then reverses the `AlterField` (drops the
       default; all rows already non-null), makes the FK nullable again, and finally 0003's reverse fills `brand` from factory names. The
       forward `AlterField(brand, default="")` costs one extra table rebuild on SQLite (fine for
       ~2,000 rows).
- **Rationale**: schema and data steps in separate migrations is Django's recommended pattern;
  each step is atomic on SQLite; a failure leaves the DB in a consistent, re-runnable state
  (e.g., after 0003 the nullable FK is filled and `brand` still exists).
- **Alternatives considered**: one migration with schema + RunPython (harder to reason about
  partial failure); keeping `brand` as a deprecated column for a release (spec says replace;
  the backup is the safety net).

## 6. Backup verification before the data migration (constitution, FR-204)

The container runs `python manage.py migrate --noinput` on every start (`docker-entrypoint.sh`),
so **deploying is running the migration**. The verification therefore happens before the deploy
is triggered.

- **Decision** (step-by-step in [quickstart.md](quickstart.md#deploy-backup-gated-constitution-development-workflow)):
  1. Announce an edit freeze to both admins for the deploy window.
  2. Record production baseline counts in the running service (`railway ssh`, `manage.py shell
     -c`): products, product images, client links, link items, distinct brand keys, and
     `showmigrations catalog` (must end at `0001`).
  3. **Verify the off-site replica**: on a workstation with `litestream version` = 0.5.21 (same
     as the image), run `litestream restore -o ./data/pre-002/db.sqlite3 "$LITESTREAM_REPLICA_URL"`
     through `railway run --service <web service>`, which injects the web service's variables
     (`LITESTREAM_REPLICA_URL`, `LITESTREAM_ACCESS_KEY_ID`, `LITESTREAM_SECRET_ACCESS_KEY`, set
     there directly or as reference variables to the bucket) into that one command without
     printing them or writing them to disk; run `PRAGMA
     integrity_check` (must print `ok`) and the same counts against the restored file
     (`DATA_DIR=./data/pre-002`, gitignored); they must equal step 2.
  4. **Rehearse**: on that restored copy, run the new branch's `migrate`; check SC-202 (product,
     image, link, item counts unchanged; factory count = distinct brand keys; zero products
     without factory) and eyeball the factory names. Optionally run `migrate catalog 0001` on a
     second copy to exercise the reverse path.
  5. **Snapshots right before deploy**:
     - **Railway volume backup (primary rollback source)**: create a manual backup of the
       service's volume (service → Backups) and wait until it is listed as completed. It is held
       by Railway outside the live volume. Railway documents limits on manual backups (see
       docs.railway.com/volumes/backups; per that page manual backups are capped relative to the
       volume size, reported as 50 %), so confirm the backup actually exists before deploying; if
       Railway refuses it, stop and resolve that first.
     - **On-volume copy (secondary, fast path)**: a consistent copy with Python's `sqlite3`
       backup API into `/data/backups/pre-002-<date>.sqlite3` via `railway ssh` (no `sqlite3` CLI
       needed in the image). It lives **on the same volume** as the live DB, so it is not an
       independent backup; it only saves a full volume restore if the volume itself is healthy.
     - The workstation copy restored in step 3 is **verification evidence only, not a rollback
       source**: there is no mechanism in this plan to upload it back onto the volume.
  6. Deploy. After start: same counts as step 2 plus factory count; open one client link.
  - **Rollback** (the old image can't run on the new schema because `brand` is gone, and the
    reverse migration merges spelling variants, so rollback means restoring the database):
    1. **Detach the replica first.** The bucket already holds post-migration state, and the
       entrypoint runs `litestream restore -if-db-not-exists -if-replica-exists` whenever the
       volume has no DB. If the old replica path stayed configured, any later empty-volume start
       would resurrect the migrated database. So set `LITESTREAM_REPLICA_URL` on the web service
       to a **fresh path** (e.g. add a `/rollback-YYYYMMDD` segment to the URL path, before any `?…` query part) before the
       restored service starts. The old path is kept read-only for forensics and deleted once the
       rollback is confirmed stable; it must never be configured again.
    2. **Primary: restore the Railway volume backup** from step 5 (service → Backups → Restore,
       then apply the staged change) together with redeploying the previous image (the last 001
       deployment, "Redeploy" in the deployments list). The previous image's entrypoint runs
       `migrate`, which is a no-op on the restored 0001 schema, then Litestream replicates the
       restored DB to the fresh path.
    3. **Secondary (volume healthy, backup restore unavailable): on-volume copy.**
       **UNVERIFIED — rehearse before relying on it.** The `Dockerfile` uses `ENTRYPOINT ["./docker-entrypoint.sh"]`, and Railway's docs don't say whether a custom start command replaces the image ENTRYPOINT or is passed to it as arguments, nor whether redeploying an old deployment picks up a changed start command. Rehearse on a scratch service before counting on this path. A stopped
       service can't be reached with `railway ssh`, so the copy is done at container start: set a
       temporary custom start command on the service, for the previous image, that copies
       `/data/backups/pre-002-<date>.sqlite3` over `/data/db.sqlite3`, deletes
       `/data/db.sqlite3-wal` and `/data/db.sqlite3-shm`, then `exec`s the normal
       `docker-entrypoint.sh`. Deploy once, verify, then **remove the override immediately**
       (otherwise every restart would roll back again).
    4. Verify counts against step 2 and open a client link.
    - Litestream 0.5 behavior when the local DB is replaced under an existing replica is **not
      verified** for the pinned 0.5.21 (0.5 replaced 0.3's "generations" with LTX files; the 0.3
      behavior can't be assumed). The fresh replica path in step 1 makes the plan independent of
      it.
- **Rationale**: "verified" means restored and checked, not just "Litestream is configured".
  The rehearsal proves the data rewrite on real data before production runs it.
- **Alternatives considered**: relying only on continuous replication (not verified); a manual
  pre-deploy `manage.py migrate` from a shell (still needs the same backup; the entrypoint would
  then no-op).

## 7. Keeping the factory out of every public response (FR-208, SC-204)

- **Decision**: guarantee it structurally and test it two ways.
  - Public code never references `factory`: `links/views.py::_cards()` keeps
    `select_related("product")` (no `product__factory`); `link_detail.html` loses the
    `card__brand` line and `catalog.css` loses `.card__brand`. Image `alt` stays the product name;
    the placeholder initial stays the product name's first letter. OG tags are unchanged (client
    label, item count, rendition URL). Rendition filenames are SHA-256 digests of image content
    (`catalog/images.py`), so upload filenames can't leak a supplier name.
  - `Product.Meta.ordering` doesn't join the factory (§4).
  - **Test A (content)**: create a factory with sentinel values (name, contact, notes that
    appear nowhere else, e.g. `"Fábrica Centinela QX7"`, `"+54 9 11 0000-7777"`,
    `"nota-secreta-qx7"`) and a link with products in it. The fixture MUST exercise every
    product-driven render path: at least one available product with a **cover image** (so the
    `<img alt>` and the `og:image` URL render) and **all optional text fields filled** (SKU,
    size curve, colors, category, description, min. quantity), plus one paused product. The 200
    case also asserts the Open Graph block explicitly: `og:title`, `og:description`, `og:url`,
    `og:image` are present, and none of their `content` values contains a sentinel. For every public outcome (200 active link,
    301 redirect, 410 deactivated, 410 expired, 404 unknown, 429 rate-limited, 404 generic path)
    assert the sentinel strings (case-insensitive) are absent from the decoded body and from all
    response header values.
  - **Test B (structure)**: wrap each public request in `CaptureQueriesContext` and assert no SQL
    mentions `catalog_factory`. This fails as soon as anyone adds `select_related`/template access
    to the factory, even if the text happens not to render.
  - Residual risk (documented, not solvable by code): an admin typing the supplier name inside a
    product name, description, SKU or category.
- **Alternatives considered**: a response middleware that scrubs factory names (fragile, costs a
  DB read per request, hides bugs instead of preventing them).

## 8. Factory admin page: bulk product entry inline (FR-209, FR-210, US3)

- **Decision**: `FactoryProductInline(unfold.admin.TabularInline)` on `FactoryAdmin`.
  - `model = Product`, `fk_name = "factory"`, `fields = ["name", "base_price", "sku",
    "size_curve", "colors", "status_label"]`, `readonly_fields = ["status_label"]` (shows
    Activo/Pausado for existing rows), `show_change_link = True` (link to the full product form
    for photos, description, category, etc., US3 scenario 4).
  - `get_queryset()` → `.not_deleted().order_by("name")` (deleted products hidden, FR-209 / edge
    case). `extra = 3`; the inline's "add another" button adds more rows (Django admin JS).
  - `can_delete = False` (products are never physically deleted, 001 FR-002; status changes stay
    on the product list/actions).
  - New rows: `status` and `currency` are not inline fields, so model defaults apply → `active`,
    `ARS`; `factory` comes from the parent; no images (FR-209).
  - Validation: the inline's ModelForm is generated from the same model fields, so it gets the
    same `MinValueValidator(0.01)` ("El precio debe ser mayor a 0."), `decimal_places=2`, required
    name and `max_length`s as the product form (FR-210). Untouched extra rows are skipped
    (`empty_permitted` + `has_changed()`).
  - Atomicity (FR-210): confirmed in Django's `_changeform_view`: the parent form and **all**
    formsets are validated (`all_valid`) before anything is saved, inside
    `transaction.atomic()`. Any invalid row → nothing saved, the page re-renders with bound data
    (typed rows kept) and per-row errors.
  - Performance: `per_page = 50` (Unfold paginated inline). Each POST then carries at most ~53
    rows × ~8 fields ≈ 450 fields, under `DATA_UPLOAD_MAX_NUMBER_FIELDS = 1000`. Without pagination
    a factory with ~120+ products would hit `TooManyFieldsSent` (400). Known UX limit: moving to
    another inline page is a GET and discards unsaved rows; the 3 empty rows are on every page,
    so the admin never needs to paginate to add products.
- **Alternatives considered**: a custom bulk-create view (constitution III says admin first);
  raising `DATA_UPLOAD_MAX_NUMBER_FIELDS` instead of paginating (slow 300-row pages, global
  setting change); capping the inline to N recent products (violates "lists the factory's
  non-deleted products").

## 9. "Asignar fábrica" action with an intermediate page (FR-211, US3 scenarios 5–6)

- **Decision**: a standard admin action on `ProductAdmin` that returns a `TemplateResponse` until
  confirmed (the same mechanism as Django's `delete_selected`).
  - First call (no `post` in POST): render `admin/catalog/product/assign_factory.html`, which
    extends `admin/base_site.html` (Unfold styles it), with: the count and a list of the selected
    products (name, current factory), an `AssignFactoryForm` (`ModelChoiceField` over all
    factories ordered by `name_key`, Unfold select widget, required), an **Asignar** submit button
    and a **Cancelar** link back to the changelist with preserved filters.
  - Confirmation form contract (checked against Django 6.1 `options.py`): the changelist only
    runs an action from a confirmation POST when `_selected_action` is present **and non-empty**
    (`changelist_view`: the "actions with confirmation" branch requires `ACTION_CHECKBOX_NAME in
    request.POST` and a non-empty `selected`; when `_selected_action` is absent the branch is
    skipped entirely and the changelist re-renders with **no warning**, a silent no-op; verified
    against Django 6.1.4). The form therefore:
    - posts to the **changelist URL with its current querystring** (`request.get_full_path()`),
      so filters/search are reapplied when Django rebuilds the queryset;
    - always includes `action=assign_factory` and `post=yes`, and **never** an `index` field (its
      presence routes the POST to the normal action-bar branch instead of the confirmation one);
    - always includes **at least one** `_selected_action`: one per selected id normally; with
      "select all N", `select_across=1` **plus** the ids that were posted from the changelist page
      (the visible page, ≤ `list_per_page`). Django ignores `_selected_action` when
      `select_across` is true (it uses the whole filtered queryset), but an empty list would make
      the changelist silently skip the action.
    - Without `select_across`, posting > ~1,000 ids would hit `DATA_UPLOAD_MAX_NUMBER_FIELDS`
      (`TooManyFieldsSent`, 400); that can only happen if the admin hand-picks more rows than one
      changelist page shows, which the default `list_per_page = 100` prevents.
  - Test: a confirmation POST with `select_across=1` and an empty `_selected_action` performs no
    change and shows no message at all, a silent no-op (documents why the template always sends
    ids); the same POST with one id moves every product of the filtered list.
  - Confirm (with `post`): validate the form; `changed = queryset.exclude(factory=target)
    .update(factory=target, updated_at=now())`; `unchanged = total − changed`. Messages:
    "{changed} producto(s) asignado(s) a «{factory}»." and, if any, "{unchanged} producto(s) ya
    estaban en esa fábrica." Return `None` → back to the changelist. Invalid form (no factory
    chosen) → re-render the page with the error.
  - Cancel is a plain link (GET), so nothing is posted and nothing changes. Leaving the page any
    other way is equivalent.
  - Deleted products can be selected (via the "Eliminados" filter) and keep their status (edge
    case). Only `factory_id` and `updated_at` change; `updated_at` is bumped deliberately because
    the product's data did change. Price, status, images and link items are untouched.
- **Alternatives considered**: Unfold "action form" in the changelist toolbar (Unfold supports
  custom actions, but a dropdown inline with the actions bar has no confirmation step, which
  FR-211 requires); a custom admin view (constitution III).

## 10. Product list, product form and link picker (FR-203, FR-205, FR-207)

- **Decision**:
  - `ProductAdmin`: `list_display` gets `factory` (sortable by `factory__name_key`) instead of
    `brand`; `list_filter = [StatusFilter, ("factory", RelatedDropdownFilter), "category"]`;
    `search_fields = ["name", "sku", "factory__name"]`; `list_select_related = ["factory"]` and
    `get_queryset()` adds `select_related("factory")` (also used by the autocomplete view);
    `ordering = ["factory__name_key", "name"]` (and the factory column sorts by
    `factory__name_key`); form fieldset replaces `brand` with `factory`;
    `autocomplete_fields = ["factory"]`.
  - `FactoryAdmin.search_fields = ["name"]` (required by `autocomplete_fields`, admin check
    E040). The autocomplete widget is wrapped by `RelatedFieldWidgetWrapper`, which shows the
    "+" button: it opens the factory add form as a popup and selects the new factory on save
    (US1 scenario 4). The selection itself happens in the admin's client-side JS
    (`RelatedObjectLookups.js`), so the automated test only asserts the server side: the product
    form renders the add link for the factory field, and a POST to the factory add view with
    `_popup=1` returns the popup response containing the new factory's pk and name. "The new
    factory is selected in the product form" is a manual check (quickstart US1).
  - `FactoryAdmin.list_display = ["name", "contact", "product_count"]` with `product_count`
    annotated as `Count("products", filter=Q(products__status__in=["active", "paused"]))`
    (FR-205 "number of non-deleted products"); `ordering = ["name_key"]`.
  - Link picker: `LinkItemInline.autocomplete_fields = ["product"]` already uses
    `ProductAdmin.get_search_results`, so adding `factory__name` to `search_fields` makes it match
    factory names (FR-207). The existing filter that hides deleted products stays.
    `LinkItemInline.get_queryset` → `select_related("product__factory", "link")` (§4), and `LinkItemForm`'s
    product queryset gets `select_related("factory")`, so labels don't trigger N+1 queries.
  - Known limitation: `icontains` on SQLite folds ASCII only, so searching "FÁBRICA" won't match
    "fábrica" (but "fabrica"/"FABRICA" vs "Fabrica" do). Accepted for admin search; optional
    improvement: `FactoryAdmin.get_search_results` also matching `name_key__contains=
    factory_key(term)`.
- **Alternatives considered**: `AutocompleteSelectFilter` for the list filter (better for
  hundreds of factories; switch later if the dropdown gets long); a plain select on the product
  form (no search, FR-203 wants search).

## 11. Dark mode CSS strategy (FR-212, FR-215)

- **Decision**:
  - All colors in `catalog.css` become custom properties on `:root` (the light set, most already
    exist). New tokens replace hard-coded colors: `--color-header` (sticky header translucent
    background), `--color-unavailable` (muted card background), `--color-tag-muted` (dark pill),
    `--color-control` (toggle border), `--shadow` per theme.
  - `:root { color-scheme: light; …light tokens… }`
  - `@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { color-scheme: dark;
    …dark tokens… } }` → automatic mode, works with JS disabled.
  - `:root[data-theme="dark"] { color-scheme: dark; …dark tokens… }` → explicit choice.
    (`:root[data-theme="light"]` needs no block: it just isn't matched by the dark media rule.)
  - The dark token block appears twice (media query + attribute). A unit test asserts both blocks
    declare identical values so they can't drift.
  - `<meta name="color-scheme" content="light dark">` in `base_public.html` so the browser canvas
    and form controls match before/while CSS loads.
  - Images are never filtered by the theme (US4 scenario 5). The 001 rule that unavailable
    products show a greyed image (FR-012) is unchanged in both themes.
  - In dark, cards get a 1 px `--color-border` outline because shadows don't separate surfaces
    on dark backgrounds.
- **Rationale**: `prefers-color-scheme` is supported since iOS 13 / Chrome 76; no JS needed for
  the default.
- **Alternatives considered**: CSS `light-dark()` (no duplication, but only Baseline since 2024:
  Safari 17.5 / Chrome 123; on older iOS WebViews inside WhatsApp the custom properties would
  become invalid and text could lose its colors, breaking SC-206); a second stylesheet with
  `media` attribute (can't be overridden by the toggle without JS swapping links).

## 12. Saved choice before first paint + toggle (FR-213, FR-214, FR-216)

- **Decision**:
  - **Head script (inline, synchronous)**, placed in `<head>` *before* the stylesheet link: reads
    `localStorage["catalog-theme"]`; if it is exactly `"light"` or `"dark"`, sets
    `document.documentElement.dataset.theme`. Wrapped in `try/catch` (private mode / storage
    disabled → silently follow the device). It runs before `<body>` is parsed and the stylesheet
    is render-blocking, so the first paint already uses the right theme (no flash).
  - **Toggle button** in the site header of `base_public.html` (so every public page has it,
    US4 scenario 6): `<button type="button" class="theme-toggle" data-theme-toggle hidden
    aria-pressed="false">` with an inline SVG icon (`aria-hidden="true"`) and visually hidden text
    "Modo oscuro". The `hidden` attribute means no button without JS (FR-213); CSS adds
    `[hidden] { display: none !important; }` so the button's own `display` can't override it.
    Touch target 44×44 px; visible `:focus-visible` outline using `--color-text`.
  - **`static/public/theme.js`** (`<script defer>`): removes `hidden`, computes the effective
    theme (`data-theme` or `matchMedia("(prefers-color-scheme: dark)")`), sets `aria-pressed`
    ("true" = dark), and on click flips `data-theme`, stores the choice (try/catch: if storage
    fails the switch still applies to the current page view, edge case), and updates
    `aria-pressed`. While no choice is saved it listens to the media query `change` event to keep
    `aria-pressed` accurate when the phone switches theme.
  - Toggle semantics: a WAI-ARIA toggle button with a fixed accessible name ("Modo oscuro") and
    `aria-pressed`, operable with Enter/Space as a native `<button>` (FR-215).
  - No cookie, no request, no endpoint: the choice never reaches the server (FR-216).
    `localStorage` is per origin, so choices reset if the domain changes (acceptable).
- **Alternatives considered**: cookie + server-rendered `data-theme` (sends the choice to the
  server and needs a write path; violates FR-216 spirit and `no-store` caching doesn't matter
  here); everything in one external blocking `<script src>` in `<head>` (CSP-friendly but adds a
  render-blocking request on first visit; reconsider if a CSP is introduced, §13); `<select>` with
  light/dark/auto (spec asks for a toggle; "auto" is reachable by clearing site data).

## 13. Content-Security-Policy and the inline script

- **Finding**: the project sets **no CSP**. `MIDDLEWARE` has no CSP middleware, there is no
  `SECURE_CSP` setting, and the admin already uses inline `onclick` handlers (`links/admin.py`
  `_copyable`). Django 6.x ships a built-in `django.middleware.csp.ContentSecurityPolicyMiddleware`
  and a `django.template.context_processors.csp` nonce processor, neither enabled.
- **Decision**: inline head script without nonce. Recorded follow-up: if a CSP is enabled later,
  add `nonce="{{ csp_nonce }}"` to the inline script (or move it to a blocking static file) and
  `theme.js` is already same-origin (`script-src 'self'`).
- **Alternatives considered**: introducing a CSP now (out of scope; would also require reworking
  the admin's inline handlers).

## 14. Colors and WCAG 2.1 AA contrast (FR-215, SC-207)

Ratios computed with the WCAG 2.1 relative-luminance formula (script in the test plan).
Translucent colors are composited over their actual background first.

**Light theme**

| Token / element | Color | Against | Ratio | Needs |
|---|---|---|---|---|
| `--color-text` (names, final price, body) | `#1b1a18` | surface `#ffffff` / bg `#f4f2ee` | 17.39 / 15.55 | 4.5 |
| `--color-muted` (intro meta, eyebrow, notice text, description, SKU) | `#6f6c66` | surface / bg | 5.23 / 4.68 | 4.5 |
| `--color-faint` **today** | `#9a968f` | surface | **2.94 ✗** | 4.5 |
| `--color-faint` **new** (struck base price, spec labels, unavailable name/price) | `#75716a` | surface / unavailable card `#fbfaf8` | 4.85 / 4.65 | 4.5 |
| Discount tag text | `#ffffff` on `#c2410c` | — | 5.18 | 4.5 |
| "No disponible" tag text | `#ffffff` on `rgb(27 26 24 / .75)` | over media `#ebe7e0` / over white photo | 8.42 / 7.68 | 4.5 |
| Toggle border (UI component) | `#8a857d` | header ≈ bg `#f4f2ee` | 3.28 | 3.0 |
| Toggle icon | `--color-text` | header | 15.7 | 3.0 |

**Dark theme**

| Token / element | Color | Against | Ratio | Needs |
|---|---|---|---|---|
| `--color-bg` / `--color-surface` | `#141312` / `#1e1d1b` | — | — | — |
| `--color-text` | `#f3f0ea` | surface / bg | 14.81 / 16.32 | 4.5 |
| `--color-muted` | `#b8b2a8` | surface / bg | 8.00 / 8.81 | 4.5 |
| `--color-faint` | `#a39d93` | surface / unavailable card `#1a1817` | 6.26 / 6.57 | 4.5 |
| Discount tag text | `#ffffff` on `#c2410c` | — | 5.18 | 4.5 |
| "No disponible" tag text | `#ffffff` on `rgb(0 0 0 / .75)` | over media `#2a2825` / over white photo | 19.81 / 10.37 | 4.5 |
| Toggle border | `#8f897f` | bg / surface | 5.35 / 4.85 | 3.0 |
| `--color-border` / `--color-media` | `#34312d` / `#2a2825` | decorative | — | — |
| Header background | `rgb(20 19 18 / .9)` | text on it | 16.32 | 4.5 |
| Unavailable card background | `rgb(30 29 27 / .55)` over bg → `#1a1817` | — | — | — |

- The placeholder letter (no image) is `aria-hidden` decoration and exempt.
- The struck base price stays distinguishable from the final price by strikethrough, smaller
  size and lighter weight (US4 scenario 5), not by color alone.
- **Decision**: these values go into `catalog.css`; `tests/unit/test_theme_css.py` parses the
  token blocks and asserts each "Needs" pair above for both themes, so a later color tweak can't
  silently break AA.

## 15. Demo data (`seed_demo`)

- **Decision**: the `SHOES` tuples keep their brand names, which become factories created with a
  `get_or_create` on `name_key` (contact like "Demo · 11 5555-0000", notes "Fábrica de
  demostración"). Products get `factory=` instead of `brand=`. `--reset` still soft-deletes demo
  products; demo factories stay (PROTECT; they're harmless and reused on the next run).
- **Rationale**: the demo should exercise the factory page inline and the list filter.

## 16. Assumptions (no questions asked; recorded per instructions)

1. Factory name normalization ignores case, Unicode composition and surrounding whitespace, but
   not internal whitespace or punctuation ("Calzados  Sur" ≠ "Calzados Sur").
2. "Asignar fábrica" bumps `updated_at` on changed products; this is metadata, not "other product
   data" in the sense of FR-211.
3. A single intermediate page (choose factory + **Asignar** button) satisfies "choose a factory
   and confirm"; the page lists the affected products so the confirmation is informed.
4. The factory admin page inline shows 50 existing products per page; pagination does not
   preserve unsaved typed rows.
5. Expected factory count is small enough (≤ ~200) for a dropdown list filter.
6. The dark theme's accent stays `#c2410c` (white text 5.18:1); a brighter orange would fail AA
   for the white tag text.
7. The light theme's `--color-faint` is darkened (`#9a968f` → `#75716a`) as part of this feature
   because FR-215/SC-207 apply to both themes and the current value fails AA.
8. The deploy window can include a short admin edit freeze (two admins, coordinated in person).
9. `railway ssh` is available for the production service (already used for `createsuperuser` in
   001's quickstart).

## 17. Test strategy (constitution V)

Constitution V's mandatory areas (pricing, discount bounds, link states, product lifecycle and
its effect on links, URL resolution) keep their 001 tests; they are updated only where fixtures
used `brand`. New tests cover this feature's rules; the full list with cases is in
[quickstart.md § Automated tests](quickstart.md#automated-tests-constitution-v). Browser-only
checks (no flash on first paint, JS-disabled rendering, WhatsApp preview) are manual scenarios in
the quickstart because adding a browser test runner would be a new dependency.
