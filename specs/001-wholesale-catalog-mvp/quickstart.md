# Quickstart & Validation Guide: Wholesale Catalog MVP

How to run the app and prove each user story works end to end. Routes and rules are defined in
[contracts/](contracts/) and [data-model.md](data-model.md); this guide doesn't repeat them.

## Prerequisites

- macOS/Linux with Python 3.14 available through uv
- `uv` (`brew install uv`)
- Docker (only to test the production image locally)
- Railway CLI (`brew install railway`) for deploy, admin creation and restore

## Local setup

```bash
uv sync
```

```bash
cp .env.example .env
```

Set at least `SECRET_KEY`, `DEBUG=true`, `SITE_URL=http://localhost:8000`, `DATA_DIR=./data`.
Settings read only environment variables, so every command loads `.env` through uv.

```bash
uv run --env-file .env python manage.py migrate
```

```bash
uv run --env-file .env python manage.py createcachetable
```

```bash
uv run --env-file .env python manage.py createsuperuser
```

```bash
uv run --env-file .env python manage.py runserver
```

Admin at `http://localhost:8000/admin/`.

## Automated tests (constitution V)

```bash
uv run pytest
```

Expected: all green. The suite MUST include tests for:

| Area | Cases that must exist |
|---|---|
| Pricing | 0 % → base price; 15 % of 48 237,50 → 41 001,88; half-up at the third decimal (e.g. 0,005 → 0,01); 60 % boundary; 12.75 % with 2 decimals |
| Discount validation | −0.01 rejected; 0 and 60 accepted; 60.01 rejected; 12.345 rejected (3 decimals) |
| Link states | active → 200; deactivated → 410; expired (date = yesterday, Argentina time) → 410; expires today → 200 until 23:59:59 ART; unknown code → 404 |
| URL resolution | canonical → 200; outdated name → 301 to canonical; code only → 301; renamed client → old URL 301 to new |
| Rate limit | 20 unknown codes from one IP → still 404; 21st → 429; a valid link from that blocked IP → still 200; valid links and 410s don't count; admin login: 10 failures from one IP (any usernames) → IP locked out |
| Product lifecycle | paused/deleted shown as "No disponible" and sorted last; all unavailable → page still 200; restore → `paused`; deleted products excluded from link picker; no physical delete possible |
| Live prices | change base price → link page shows the new base and recalculated final price on the next request |
| Images | > 5 MB rejected; 6th image rejected; HEIC accepted and rendered as WebP; originals path → 404 |
| Headers | link pages send `no-store`, `noindex`, `no-referrer`; 410/404 pages contain no client name |

## Manual validation scenarios

### US1: manage the base catalog

1. Log in at `/admin/` with a wrong password → error shown. Log in correctly → admin index.
2. Create a product with only the required fields → saved as `active`.
3. Create a product with all fields and 3 images, one of them HEIC from an iPhone → saved; the
   list shows the cover thumbnail.
4. Try to add a 6th image and a 7 MB image → each is rejected with a clear message; the other
   fields keep their values.
5. Change the base price → saved.
6. Pause it, then reactivate it. Delete it → it disappears from the list. Filter "Eliminados" →
   it's there. Restore it → it comes back as `paused`.

### US2: client links with discounts

1. Create a link "Zapatería Núñez" with 3 products. Discounts: 15, 12.5 and 0.
2. Try 60.01, −1 and 12.345 → each rejected with the message from [contracts/admin.md](contracts/admin.md).
3. Save → the URL looks like `/c/zapateria-nunez-xxxxxxxx/` and can be copied.
4. Set the expiry to today → the link still opens. Set it to yesterday → the link shows the
   "no longer available" page (410).
5. Deactivate it from the list → the public page shows 410 immediately. Reactivate it → 200.

### US3: public client view

1. Open the link in a private window on a phone (or browser mobile emulation), no login.
2. Discounted products: struck-through base price, larger final price, discount badge.
   0 % product: only the base price, no strikethrough.
3. Pause one product in the admin → reload: it shows "No disponible" at the end of the list.
4. Pause all products → every card shows "No disponible"; the page still loads.
5. Rename the client to "Zapatería Núñez SRL" → the old URL redirects to the new one.
6. Change a product's base price → reload: new base and recalculated final price.
7. Open `/c/zzzzzzzz/` → "not found" page with no admin links.
8. Disable JavaScript → the page is fully readable.
9. Paste the link into WhatsApp → the preview shows "Catálogo para Zapatería Núñez SRL" and a
   product image (needs a public URL: run this check on Railway).

## Production image locally

```bash
docker build -t wholesale-catalog .
```

```bash
docker run --rm -p 8000:8000 --env-file .env -v "$PWD/data:/data" wholesale-catalog
```

Expected: `/healthz` returns `ok`; container memory stays under 512 MB (`docker stats`).
With `LITESTREAM_REPLICA_URL` empty, the entrypoint starts gunicorn without replication
(research §5), so no bucket is needed locally.

## Deploy to Railway

1. Create a Railway project with one service from this repository (Dockerfile build).
2. Add a volume mounted at `/data`.
3. Create the backup bucket and set the Litestream variables.
4. Set the environment variables from `.env.example` (`DEBUG=false`, real `SECRET_KEY`,
   `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `SITE_URL`, `TRUSTED_PROXY_HOPS=2`).
   `ALLOWED_HOSTS` MUST also include the host Railway's health checker sends
   (`healthcheck.railway.app` per Railway's docs; confirm on the first deploy), or every health
   check gets a 400 and the deploy fails.
5. Set the health check path to `/healthz`. Deploy.
6. Create both admins: open a shell in the running service, then run
   `python manage.py createsuperuser` twice inside it.

```bash
railway ssh
```

7. Enable scheduled volume backups for the service.
8. Before sending the first link to a client: add the custom domain, update `ALLOWED_HOSTS`,
   `CSRF_TRUSTED_ORIGINS` and `SITE_URL`, and redo US3 step 9.

## Restore drill (do once before go-live)

1. Create a scratch service/volume (or use a local Docker volume).
2. Run `litestream restore -o /data/db.sqlite3 <replica URL>` with the bucket credentials.
3. Start the app on the restored database → admin logs in, links open with the expected prices.
4. Write down how long it took and any missing step in this section.
