# wholesale-catalog

A wholesale product catalog with prices, plus shareable per-client links that show each client
a chosen set of products with their own discounts.

- **Admins** (two accounts) manage products, images, prices and client links in a Django admin
  (Unfold theme).
- **Clients** open their link from WhatsApp, with no login, and see a mobile-first catalog with
  live prices: base price struck through, discounted price bigger, unavailable products last.
- **Factories** (fábricas) group products by supplier, with contact and notes. A factory's name is
  the brand clients see; its contact and notes are admin-only. Products can be entered in bulk on a
  factory's page or imported from the supplier's PDFs.
- **Dark mode** on the client page: follows the phone's setting (no JavaScript needed), with a
  toggle whose choice is remembered on the device.

Stack: Django 6.1 on Python 3.14, SQLite (WAL) backed up continuously with Litestream, one Docker
image on Railway. Why each piece was chosen: `specs/001-wholesale-catalog-mvp/research.md`.

## Local setup

```bash
brew install uv
```

```bash
uv sync
```

```bash
cp .env.example .env
```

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

Admin: <http://localhost:8000/admin/>. Full validation guide:
`specs/001-wholesale-catalog-mvp/quickstart.md`.

## Tests

```bash
uv run pytest
```

## Configuration

Every setting is an environment variable, documented in [`.env.example`](.env.example).
The ones that matter in production: `SECRET_KEY`, `DEBUG=false`, `ALLOWED_HOSTS`,
`CSRF_TRUSTED_ORIGINS`, `SITE_URL`, `TRUSTED_PROXY_HOPS`, `DATA_DIR=/data`, and the
`LITESTREAM_*` backup variables.

## Deploy (Railway)

One service built from the `Dockerfile`, one replica, a volume mounted at `/data`, health check
on `/healthz` (see `railway.json`). The container restores the database from the backup if the
volume is empty, runs migrations, then starts gunicorn under Litestream.

Admin accounts are created inside the running service:

```bash
railway ssh
```

then `python manage.py createsuperuser`. There is no sign-up page and no user screen in the
admin, on purpose.

Step-by-step deploy and the restore drill: `specs/001-wholesale-catalog-mvp/quickstart.md`.

Production already has feature 002's migrations (`catalog` 0002-0005) applied: never edit or renumber
them. Verify a database backup before deploying any new migration
(`specs/002-fabricas-modo-oscuro/quickstart.md` § Deploy).

## Backups and restore

- Database: Litestream replicates continuously to the bucket in `LITESTREAM_REPLICA_URL`.
- Images: Railway's scheduled volume backups.
- Restore: start the service on an empty volume; the entrypoint runs `litestream restore`
  automatically. Rehearse it once before go-live.
