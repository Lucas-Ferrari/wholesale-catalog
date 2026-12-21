# wholesale-catalog: agent guide

**The rules live in `.specify/memory/constitution.md`.** This file never overrides it.
Feature docs: `specs/001-wholesale-catalog-mvp/` (spec, plan, research, data model, contracts, tasks).

## Commands

```bash
uv sync                                   # install (Python 3.14, versions from uv.lock)
uv run pytest                             # all tests (required before merging, constitution V)
uv run --env-file .env python manage.py runserver
uv run --env-file .env python manage.py makemigrations
```

There is no JS/CSS build step. Don't add one without a plan justification (constitution I).

## Layout

```text
config/        settings (env vars only), urls, wsgi
catalog/       Product, ProductImage, pricing.py (ONLY price function), images.py, admin
links/         ClientLink, LinkItem, codes.py, ratelimit.py, public views + templates, admin
static/public/ client page CSS (hand-written)
tests/         unit/ and integration/ (pytest + pytest-django), fixtures in conftest.py
```

## Rules that are easy to break

- Money is `Decimal`, never `float`. Prices on links are computed with `catalog.pricing.final_price`
  on every request and never stored.
- Products are never physically deleted (`status` = active / paused / deleted).
- Public routes are GET/HEAD only and send `no-store`, `noindex`, `no-referrer`.
- Only unknown link codes are rate-limited. Existing links are never blocked.
- Admin accounts: `createsuperuser` / `changepassword` only. User/Group admin screens stay unregistered.
- New dependencies need a justification in the plan.
- Conventional Commits.
