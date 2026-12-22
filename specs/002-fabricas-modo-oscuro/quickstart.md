# Quickstart & Validation Guide: Factories (Fábricas) & Client Dark Mode

How to prove feature 002 works end to end, and how to deploy its data migration safely. Rules
live in [contracts/](contracts/) and [data-model.md](data-model.md); local setup is the same as
[001 quickstart](../001-wholesale-catalog-mvp/quickstart.md#local-setup).

## Prerequisites

- 001 local setup done (`uv sync`, `.env`, `createcachetable`, a superuser)
- For the deploy: Railway CLI logged in and linked to the project; Litestream on the workstation
  (`brew install litestream`) whose `litestream version` prints **0.5.21**, the version pinned in
  the `Dockerfile` (install that release's binary if Homebrew has another); `sqlite3` (bundled
  with macOS). Bucket URL and credentials are **not** copied anywhere: they are the web service's
  variables (`LITESTREAM_REPLICA_URL`, `LITESTREAM_ACCESS_KEY_ID`,
  `LITESTREAM_SECRET_ACCESS_KEY`, set directly or as reference variables to the bucket) and are
  injected per command with `railway run --service <web service> -- …`. Don't print them
  (`railway variables` would).

## Local run

```bash
uv run --env-file .env python manage.py migrate
```

Expected: `catalog.0002_factory`, `0003_backfill_factories`, `0004_product_factory_required`
applied. On a DB that already had 001 products, each distinct brand is now a factory.

```bash
uv run --env-file .env python manage.py seed_demo
```

Expected: 5 demo factories (Andes Calzados, Patagonia Steps, Cuero Fino, Costa Azul, Ruta 40),
10 products, 1 link.

```bash
uv run --env-file .env python manage.py runserver
```

## Automated tests (constitution V)

```bash
uv run pytest
```

Expected: all green, including the 001 suite (fixtures updated from `brand` to `factory`). New
tests that MUST exist:

| Area | Cases |
|---|---|
| Factory name rules | trim on save; `"Calzados Sur"` then `"calzados sur "` → "Ya existe una fábrica con ese nombre."; Unicode: `"ÑANDÚ"` vs `"ñandú"` and precomposed vs decomposed `"á"` → duplicate; 120 chars OK, 121 rejected; blank rejected; editing a factory without renaming it is not a duplicate of itself |
| Factory deletion | factory with an active, a paused or only a **deleted** product → `ProtectedError` / admin refuses; empty factory → deleted |
| Product ↔ factory | product without factory rejected (form + DB); product form shows the factory autocomplete with the "+" add link; POST to the factory add view with `_popup=1` returns the popup response containing the new factory's pk and name (the selection in the product form is client-side JS → manual, US1 step 4) |
| Migration backfill (MigrationExecutor, 0001 → 0004; `@pytest.mark.django_db(transaction=True)`; fixture finalizer migrates forward to the latest migrations so later tests see the current schema) | `Calzados Sur` ×2 + `calzados sur` → one factory named "Calzados Sur"; tie → earliest product's spelling; blank/whitespace brand → "Sin fábrica"; products in every status assigned; counts of products, images, links, link items unchanged; `base_price`, `status`, `updated_at` unchanged; reverse (0004 → 0001) on a **non-empty** table succeeds (guards the `AlterField(brand, default="")` before `RemoveField`) and restores `brand` from factory names |
| Factory page inline | 10 valid rows in one save → 10 products, `active`, `ARS`, this factory, no images; 1 valid + 1 with price 0 (and 1 with empty price) → nothing saved, row error "El precio debe ser mayor a 0." / required, typed values re-rendered; existing non-deleted products listed, deleted ones not; 3 empty rows present; no delete checkbox; > 50 products → paginated, POST under 1,000 fields |
| Factory list | columns name/contact/count; count excludes deleted products; search by name |
| Product list | factory column; filter by factory; search by factory name; no N+1 (query count independent of rows) |
| Assign action | intermediate page lists the selection; confirm → all moved, message with changed count, "ya estaban" count for products already there; price/status/images/link items unchanged; deleted products keep `deleted`; no factory chosen → error, nothing changes; cancel link → nothing changes; `select_across=1` + one `_selected_action` over a filtered list moves exactly the filtered products; confirmation POST with `select_across=1` and **no** `_selected_action` is a silent no-op: nothing changes and no message is shown (why the template always sends ids); the rendered confirmation form has `action`, `post`, ≥ 1 `_selected_action`, no `index`, and posts to the changelist URL with the querystring |
| Link picker | autocomplete term = factory name returns its active/paused products, not deleted ones |
| Factory leak (SC-204) | fixture: products in the sentinel factory with a **cover image** and **every optional text field filled** (SKU, size curve, colors, category, description, min. quantity), plus a paused one; sentinel factory name/contact/notes absent (case-insensitive) from body and headers of: active link 200, non-canonical 301, deactivated 410, expired 410, unknown 404, rate-limited 429, generic 404; no SQL touching `catalog_factory` during any of those requests; no `card__brand` in the 200 page; the 200 page's Open Graph block (`og:title`, `og:description`, `og:url`, `og:image`) is present and none of its values contains a sentinel; the `<img alt>` equals the product name |
| Theme markup | every public template: `meta color-scheme`, inline theme script appears before the stylesheet link, toggle button has `hidden` and `aria-pressed`, `theme.js` referenced with `defer`; `/static/public/theme.js` exists; public routes still GET/HEAD only and headers unchanged |
| Theme CSS (SC-207) | the two dark token blocks (media query and `[data-theme="dark"]`) are identical; every color pair in [research.md §14](research.md) meets its ratio in both themes |
| 001 regression | pricing, discount bounds, link states, lifecycle, URL resolution, rate limit, images: unchanged and green |

## Manual validation scenarios

### US1: factories and products

1. `/admin/catalog/factory/add/` → create "Calzados Sur" with a phone and a note → listed with 0
   products.
2. Try "calzados sur " → "Ya existe una fábrica con ese nombre.".
3. Add a product: the Fábrica field searches as you type; save without a factory → required error.
4. On the product form press "+" next to Fábrica, create "Pampa" in the popup → the popup closes
   and "Pampa" is selected in the field (manual: client-side admin JS).
5. Product list: Fábrica column, filter by "Pampa", search "pampa" → the product appears.
6. Try to delete "Calzados Sur" while it has a product (also after soft-deleting that product) →
   refused with the list of products. Delete an empty factory → gone.

### US2: hidden from clients

1. Create a link with products from two factories; open it in a private window.
2. Cards show name, photo, prices, tag, specs; no brand/factory line.
3. View source (and `curl -s <url> | grep -i "<factory name>"`) → no match. Same for a
   deactivated link, `/c/zzzzzzzz/` and a WhatsApp preview on Railway.

### US3: bulk entry

1. Open a factory → the inline lists its non-deleted products and 3 empty rows.
2. Fill 10 rows (press "Agregar otro/a Producto" for more), one with price `0` → save: error on that
   row only, the other 9 still typed, nothing created. Fix it → save: 10 new active products, no
   photos. Time it (SC-201: < 5 minutes).
3. Open one of them from the row link → add photos and description as usual.
4. Product list: filter another factory, select 5, **Asignar fábrica** → choose a factory →
   **Asignar** → "5 producto(s) asignado(s) a «…»". Repeat with one already there → "ya estaban"
   message. Start again and press **Cancelar** → nothing changed (SC-203: < 30 s for 20).

### US4: dark mode (phone or devtools emulation)

1. Device dark, fresh private window → page dark on first paint, no white flash (SC-205). Check
   404 (`/c/zzzzzzzz/`) and a 410 link too.
2. Device light → light.
3. Press the toggle → switches immediately; reload, open another link, close and reopen the
   browser → choice kept regardless of the device setting.
4. Keyboard: Tab to the toggle, focus ring visible, Enter/Space switch it; a screen reader
   announces "Modo oscuro, botón de alternancia, activado/desactivado".
5. Disable JavaScript → no toggle; page follows the device in both settings; prices, struck base
   price, discount tag and "No disponible" readable (SC-206).
6. Private mode with storage blocked (e.g. Safari "Block all cookies") → toggle still switches;
   next visit follows the device.
7. **Real phone, WhatsApp in-app browser**: send a link to yourself on WhatsApp (iPhone and
   Android if available), open it from the chat, press the toggle, close the in-app browser, open
   the link again from WhatsApp → note whether the choice persisted. In-app browsers may keep
   storage isolated from the regular browser or ephemeral; if it doesn't persist there, the page
   must still follow the phone setting and switch per view (spec edge case "browser doesn't let
   pages remember settings"). Record the result in this section.
8. Spot-check contrast with the browser's accessibility inspector in both themes against
   [research.md §14](research.md) (SC-207).

## Deploy (backup-gated, constitution Development Workflow)

The entrypoint runs `migrate` on start, so **triggering the deploy runs the data migration**.
Do every step below before merging/deploying; stop if any check fails.

1. **Freeze**: tell both admins not to edit the catalog until step 7 finishes.
2. **Baseline in production** (inside the running service):

   ```bash
   railway ssh
   ```

   Then, in that shell, run `python manage.py showmigrations catalog` (last applied must be
   `0001_initial`) and record with `python manage.py shell -c` the counts of `Product`,
   `ProductImage`, `ClientLink`, `LinkItem`, and the number of distinct brand keys
   (`brand.strip().casefold()`, empty counted as one).
3. **Verify the off-site replica** on the workstation (`./data/` is gitignored; credentials come
   from the web service's variables via `railway run`, see Prerequisites):

   ```bash
   litestream version
   ```

   Expected `0.5.21` (same as the image).

   ```bash
   mkdir -p ./data/pre-002
   ```

   ```bash
   railway run --service <web service> -- sh -c 'litestream restore -o ./data/pre-002/db.sqlite3 "$LITESTREAM_REPLICA_URL"'
   ```

   ```bash
   sqlite3 ./data/pre-002/db.sqlite3 "PRAGMA integrity_check"
   ```

   Expected `ok`. Run the same counts with `DATA_DIR=./data/pre-002` (e.g.
   `DATA_DIR=./data/pre-002 uv run --env-file .env python manage.py shell -c …` on the **001**
   code: `git switch 001-wholesale-catalog-mvp`, since `main` only has the initial commit; switch back with
   `git switch 002-fabricas-modo-oscuro` afterwards) → identical to step 2. This is the "verified backup" check. The workstation copy is **verification evidence only, not
   a rollback source** (no mechanism to upload it back onto the volume); rollback uses step 5.
4. **Rehearse** on a copy of the restored file, with this branch checked out:

   ```bash
   cp -R ./data/pre-002 ./data/rehearsal
   ```

   ```bash
   DATA_DIR=./data/rehearsal uv run --env-file .env python manage.py migrate
   ```

   Check SC-202 against step 2: same product/image/link/item counts, factory count = distinct
   brand keys, zero products without factory; read the factory list in the admin
   (`DATA_DIR=./data/rehearsal … runserver`) for odd names. Optional: on another copy run
   `migrate catalog 0001` after migrating, to exercise the reverse path.
5. **Snapshot right before deploy**:
   - **Railway volume backup (primary rollback source)**: dashboard → web service → Backups →
     create a manual backup; wait until it is listed as completed. Railway limits manual backups
     relative to the volume size (docs.railway.com/volumes/backups, reported as 50 % of the
     volume); if the backup is refused or missing, **stop**.
   - **On-volume copy (secondary)**: inside `railway ssh`, `mkdir -p /data/backups` and copy the
     live DB with Python's `sqlite3` backup API (`sqlite3.connect('/data/db.sqlite3').backup(...)`
     into `/data/backups/pre-002-YYYYMMDD.sqlite3`); confirm the file size is close to the live DB.
     This copy is on the **same volume**: not an independent backup, only a fast path while the
     volume is healthy.
   - Note the current `LITESTREAM_REPLICA_URL` path (not the credentials) for the rollback.
6. **Deploy** (merge to `main` / Railway deploy). Watch the logs for the three migrations.
7. **Post-deploy check**: in `railway ssh`, counts equal step 2, factory count equals the
   distinct brand keys, `showmigrations catalog` ends at `0004`. Open one client link (200, no
   brand line) and the admin factory list. Lift the freeze.
8. Delete `./data/pre-002` and `./data/rehearsal` from the workstation (they contain client data).
   Remove `/data/backups/pre-002-*.sqlite3` after a week without issues.

**Rollback** (if step 6 or 7 fails). The old image can't run on the new schema and the reverse
migration merges brand spelling variants, so rollback = restore the database. Don't use
`migrate catalog 0001` in production.

1. **Detach the old replica first.** The bucket now holds post-migration state, and the
   entrypoint runs `litestream restore -if-db-not-exists -if-replica-exists` whenever the volume
   has no DB, so a later empty-volume start would bring the migrated data back. On the web
   service set `LITESTREAM_REPLICA_URL` to a **fresh path** (add a `/rollback-YYYYMMDD` segment to the path, before any `?…`
   query part of the URL),
   staged together with the restore below. Never configure the old path again; delete it from
   the bucket once the rollback has been stable for a week.
2. **Primary: restore the Railway volume backup** from step 5 (web service → Backups → Restore,
   then apply the staged changes) and redeploy the **previous (001) deployment** from the
   deployments list. Its entrypoint finds a DB on the volume (no Litestream restore), `migrate`
   is a no-op on the 0001 schema, and Litestream replicates the restored DB to the fresh path.
3. **Secondary, only if the backup restore is unavailable and the volume is healthy**:
   **UNVERIFIED — rehearse before relying on it.** The `Dockerfile` uses `ENTRYPOINT ["./docker-entrypoint.sh"]`, and Railway's docs don't say whether a custom start command replaces the image ENTRYPOINT or is passed to it as arguments, nor whether redeploying an old deployment picks up a changed start command. Rehearse on a scratch service before counting on this path. A stopped
   service can't be reached with `railway ssh`, so do the copy at container start. Temporarily
   set the service's custom start command (for the previous image) to a shell command that copies
   `/data/backups/pre-002-YYYYMMDD.sqlite3` over `/data/db.sqlite3`, deletes
   `/data/db.sqlite3-wal` and `/data/db.sqlite3-shm`, then `exec`s `./docker-entrypoint.sh`.
   Deploy once, verify, then **remove the override immediately** (every restart would otherwise
   roll back again). Step 1 applies here too.
4. Verify: counts equal step 2, `showmigrations catalog` ends at `0001`, a client link opens.

Litestream 0.5.21's behavior when the local DB is replaced under an existing replica is not
verified (0.5 dropped 0.3's "generations" for LTX files); the fresh replica path in step 1 makes
the rollback independent of it.
