# Implementation Plan: Wholesale Product Catalog & Custom Client Links (MVP)

**Branch**: `001-wholesale-catalog-mvp` | **Date**: 2026-12-16 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-wholesale-catalog-mvp/spec.md`

## Summary

Two administrators manage a multi-brand product catalog and build per-client shareable links
with per-product discounts (0–60 %, 2 decimals). Clients open the link from WhatsApp without
logging in and see a mobile-first, read-only catalog with live prices.

Technical approach: a single Django 6.1 project (Python 3.14) on SQLite, deployed as one Docker
image on Railway with a persistent volume. Administrators use the Django admin themed with
Unfold (products, images, links with an inline product/discount table). Clients get a
server-rendered template at `/c/<client-name>-<code>`. Discounted prices are computed on every
request by one pricing function using `Decimal` with round-half-up. Images are converted to WebP
renditions on upload; originals are never served. The database is replicated continuously with
Litestream. Details and alternatives: [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.14

**Primary Dependencies**: Django 6.1.x, django-unfold 0.112.x, Pillow 13.x, pillow-heif 1.9.x,
django-axes 9.1.x, whitenoise 6.12.x, gunicorn 27.x; Litestream 0.5.x (binary in the image)

**Storage**: SQLite (WAL mode) at `/data/db.sqlite3`; media files on the same Railway volume
(`/data/media`); continuous DB replication with Litestream to S3-compatible object storage

**Testing**: pytest 9.x + pytest-django 4.14.x

**Target Platform**: Linux container (Docker) on Railway, one service, one replica, one volume

**Project Type**: Server-rendered web application (Django monolith)

**Performance Goals**: Public link page server response ≤ 300 ms p95 for a link with up to 100
products; cover-image renditions ≤ 150 KB each; total first-load weight of a 30-product link
≤ 3 MB on mobile

**Constraints**: ≤ 512 MB RAM total; single instance (SQLite + volume); no Node/JS build step;
Spanish (es-AR) UI; times in `America/Argentina/Buenos_Aires`; prices never cached stale

**Scale/Scope**: 2 admin users; up to ~2,000 products × 5 images; up to ~500 live client links;
tens of public page views per day

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Gate | Pre-research | Post-design |
|---|---|---|---|
| I. Simple Monolith First | One Django project, one container, one SQLite DB, ≤ 512 MB, no broker/cache server/SPA | ✅ | ✅ Two Django apps in one project; DB cache table instead of Redis; gunicorn 2 workers |
| II. Money Is Exact | `Decimal` only, 2 dp, half-up, currency per amount, derived prices never stored, pricing in one place | ✅ | ✅ `catalog/pricing.py` is the only price function; `LinkItem` stores only the discount |
| III. Admin first / custom client pages | Unfold admin for operators; public pages are templates, readable without JS, no admin assets | ✅ | ✅ No custom admin views needed; public template uses plain CSS, zero JS |
| IV. Secure public links | Read-only public routes; 8-char crypto codes; rate-limit failed lookups and logins; noindex + no-referrer; no stale cache; CLI-only admins; env secrets; validated uploads, originals private | ✅ | ✅ See [contracts/public-routes.md](contracts/public-routes.md) |
| V. Tested business rules | pytest coverage of pricing, discount bounds, link states, product lifecycle, URL resolution | ✅ | ✅ Test scenarios listed in [quickstart.md](quickstart.md) |
| VI. Human-confirmed imports | Imports go through staging + confirmation | ✅ N/A (imports out of scope) | ✅ N/A; product model keeps `sku` + `brand` so a future importer can match rows |
| Constraints: versions pinned after verification | Versions checked against PyPI/GitHub on 2026-12-16 | ✅ | ✅ [research.md §1](research.md) |
| Constraints: each dependency justified | Every third-party package has a reason | ✅ | ✅ [research.md §2](research.md) |

**Result**: PASS. No violations, so Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/001-wholesale-catalog-mvp/
├── plan.md              # This file
├── research.md          # Phase 0: decisions, versions, alternatives
├── data-model.md        # Phase 1: entities, fields, validation, state
├── quickstart.md        # Phase 1: run + validation scenarios
├── contracts/
│   ├── public-routes.md # Public HTTP contract (client link pages, media)
│   └── admin.md         # Admin panel contract (what each admin screen must offer)
└── tasks.md             # Phase 2 output (/speckit-tasks, not created here)
```

### Source Code (repository root)

```text
pyproject.toml              # dependencies (uv), pytest config
uv.lock
Dockerfile                  # python:3.14-slim + litestream binary
docker-entrypoint.sh        # migrate → litestream replicate -exec gunicorn
litestream.yml
railway.json                # build/deploy settings, healthcheck path, volume mount
.env.example                # documented environment variables

config/
├── settings.py             # single settings module, all config from env vars
├── urls.py                 # /admin/, /c/..., /media/r/..., /healthz
└── wsgi.py

catalog/                    # products, images, pricing
├── models.py               # Product, ProductImage
├── pricing.py              # final_price(base, discount) – the ONLY price function
├── images.py               # validation + WebP rendition generation
├── admin.py                # ProductAdmin (Unfold) + ProductImage inline
├── templatetags/money.py   # `ars` filter → "$ 48.237,51"
└── migrations/

links/                      # client links + public view
├── models.py               # ClientLink, LinkItem
├── codes.py                # 8-char code generation, client-name slug
├── ratelimit.py            # failed-lookup limiter (Django DB cache)
├── views.py                # public link view, rendition serving, healthz
├── admin.py                # ClientLinkAdmin (Unfold) + LinkItem inline
├── templates/links/
│   ├── link_detail.html
│   ├── link_unavailable.html
│   └── link_not_found.html
└── migrations/

static/public/catalog.css   # hand-written CSS for the client page (no build step)

tests/
├── unit/                   # pricing, codes/slugs, image validation
└── integration/            # public view states, redirects, rate limit, admin rules
```

**Structure Decision**: single Django project with two apps. `catalog` owns products, images
and the pricing rule. `links` owns client links and everything public-facing. The client page
depends on `catalog.pricing`; the catalog depends on nothing in `links`. There's no `frontend/`
because the client page is one server-rendered template with plain CSS.

## Complexity Tracking

> No constitution violations. Nothing to justify.
