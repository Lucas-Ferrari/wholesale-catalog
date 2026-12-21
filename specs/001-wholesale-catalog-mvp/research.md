# Research: Wholesale Catalog MVP

Phase 0 output for [plan.md](plan.md). Each entry: **Decision**, **Rationale**, **Alternatives
considered**. Stack-level choices (Django monolith, Unfold, SQLite, 8-char codes) were made with
the stakeholder before planning and are recorded in the [constitution](../../.specify/memory/constitution.md);
this file covers the rest.

## 1. Verified versions (checked 2026-12-16)

Source: PyPI JSON API, GitHub releases API, endoflife.date.

| Component | Version to pin | Released | Notes |
|---|---|---|---|
| Python | 3.14.x | — | EOL 2030-10-31. Unfold requires ≥ 3.13 |
| Django | 6.1.x (6.1.4) | 2026-12-02 | Supports Python 3.12–3.15. EOL 2027-12-31 (see §3) |
| django-unfold | 0.112.x | 2026-12-07 | Declares Django 5.2 / 6.0 / 6.1 |
| Pillow | 13.0.x | 2026-10-16 | cp314 manylinux wheels available |
| pillow-heif | 1.9.x | 2026-11-24 | Requires Pillow ≥ 13; cp314 manylinux wheels available |
| django-axes | 9.1.x | 2026-11-22 | Declares Django 5.2 / 6.0 / 6.1 |
| whitenoise | 6.12.x | 2026-02-27 | Declares up to Django 6.0 only ⚠️ |
| gunicorn | 27.0.x | 2026-11-12 | |
| pytest | 9.2.x | 2026-10-27 | |
| pytest-django | 4.14.x | 2026-08-10 | Declares up to Django 6.0 only ⚠️ |
| Litestream | 0.5.21 | 2026-12-15 | Binary copied into the image |

⚠️ **Risk**: whitenoise and pytest-django are pure Python and don't yet *declare* Django 6.1
support. Both are very likely fine, but the first setup task MUST run the test suite and
`collectstatic` on Django 6.1 to confirm. Fallback if either breaks: Django 6.0.x (supported
until 2027-04-30) until they catch up.

✅ **Result (T005, 2026-12-16)**: on Django 6.1.4 + Python 3.14.11 the full suite (140 tests)
passes with pytest-django 4.14.0, and `collectstatic` with whitenoise 6.12.0 post-processes
cleanly. Staying on Django 6.1. Notes from the run:
- Django 6.1 deprecates overriding `ModelAdmin.get_actions()` without the new
  `action_location` parameter; `ProductAdmin` uses the new signature.
- Django `%`-formats validator and constraint messages, so a literal `%` in a message must be
  written `%%` (the discount range message).
- `uv` was installed from PyPI (0.13.17): Homebrew has no bottle for Intel macOS and builds it
  from source. The Dockerfile pins the same uv version.

## 2. Dependencies and why each one exists

| Package | Why it's needed | Why not build it ourselves |
|---|---|---|
| django-unfold | Admin theme the stakeholder chose | — |
| Pillow | Read/resize/convert images to WebP | No standard-library alternative |
| pillow-heif | Accept HEIC from iPhones (spec FR-003a) | Pillow can't read HEIC without it |
| django-axes | Lock out repeated failed admin logins (constitution IV) | Login lockout has many edge cases; axes is the standard, maintained, DB-backed |
| whitenoise | Serve static files (admin + client CSS) from gunicorn | Avoids a separate web server/CDN for static files |
| gunicorn | Production WSGI server | Django's dev server isn't for production |
| pytest, pytest-django | Tests (constitution V) | — |

**Rejected dependencies**:
- **django-ratelimit**: last release 2023-07-24, no declared support for current Django. The
  failed-lookup limiter is ~30 lines on top of Django's cache framework, so we write it (§7).
- **django-environ / python-dotenv**: `os.environ` with a few helper functions covers ~10 variables.
- **django-import-export**: imports are out of scope for this MVP (revisit with the import feature).
- **Tailwind / Node toolchain**: one public template doesn't justify a build step (§10).

## 3. Django version strategy

- **Decision**: start on Django 6.1, upgrade to 6.2 LTS once it's released (Django ships each
  X.2 LTS in April, so expected around April 2027), then stay on 6.2 until its EOL.
- **Rationale**: 6.1 → 6.2 is a small single step. 6.2 LTS then gets ~3 years of support.
- **Alternatives considered**: Django 5.2 LTS (EOL 2028-04-30). Rejected: it would force a
  two-major jump (5.2 → 6.2) later, and Unfold/axes development targets 6.x.

## 4. Hosting and deployment

- **Decision**: Railway, one service built from the repository's `Dockerfile`, one replica,
  one volume mounted at `/data`. Container start: run migrations, then
  `litestream replicate -exec "gunicorn ..."` so Litestream supervises the app process.
  Health check at `/healthz`. Custom domain added before the first link is sent to a client;
  until then the Railway subdomain is used for testing only.
- **Rationale**: stakeholder choice. No server to maintain, HTTPS and deploys handled, ~US$5/month
  range. A volume restricts the service to one replica, which matches SQLite (constitution I).
- **Alternatives considered**: a VPS (cheaper but needs OS/Docker/Caddy maintenance); Fly.io
  (similar model, no advantage for this team).

## 5. Database: SQLite settings, backup and restore

- **Decision**:
  - SQLite at `/data/db.sqlite3` with Django's SQLite `OPTIONS`: `init_command` setting
    `journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=5000`, and
    `transaction_mode="IMMEDIATE"` (prevents "database is locked" errors on concurrent writes).
  - **Litestream** replicates the database continuously to an S3-compatible bucket
    (default: a Railway bucket in the same project; Cloudflare R2 is a drop-in alternative).
    Credentials come from environment variables. If `LITESTREAM_REPLICA_URL` is empty, the
    entrypoint starts gunicorn directly without replication (local development only); in
    production (`DEBUG=false`) an empty replica URL MUST log a loud warning at startup.
  - Media files (on the same volume) are covered by Railway's scheduled volume backups.
  - The restore procedure (`litestream restore` into an empty volume) is documented in
    [quickstart.md](quickstart.md) and MUST be tested once before go-live.
- **Rationale**: continuous point-in-time replication for the data that matters most (prices,
  links) at near-zero cost; the volume backup covers images, which change rarely.
- **Alternatives considered**: Postgres (needs a second service and costs more, no benefit at
  this scale); nightly `sqlite3 .backup` cron (loses up to a day of edits).
- **To verify during the deploy task**: Railway bucket ↔ Litestream S3 compatibility, and the
  exact Railway volume-backup schedule options.

## 6. Images: validation, renditions, serving

- **Decision**:
  - Validation on upload: max 5 images per product (inline `max_num` + model-level check),
    max 5 MB per file, formats detected by Pillow from the file content (JPEG, PNG, WebP, HEIC),
    not from the extension.
  - Originals saved under `/data/media/originals/` (never routed publicly).
  - On save, generate two WebP renditions (quality ~80, EXIF orientation applied, metadata
    stripped): **480 px wide** (product cards) and **1200 px wide** (full view and WhatsApp
    preview image). Filenames include a content hash → `/data/media/renditions/<hash>-480.webp`.
  - Renditions generated synchronously in the admin request (a 5 MB photo takes ~1 s; no queue
    needed at this scale).
  - Public serving: a Django view at `/media/r/<filename>` that only serves files from the
    renditions directory, with `Cache-Control: public, max-age=31536000, immutable`
    (safe because filenames are content-hashed).
  - gunicorn runs with `gthread` workers (2 workers × 4 threads) so a slow mobile download
    doesn't block other requests.
- **Rationale**: phone photos are 3–5 MB; a 480 px WebP is usually under 100 KB. Hashed names
  allow permanent browser caching and, later, Cloudflare edge caching with no extra code.
- **Alternatives considered**: serving originals (too heavy, and the spec forbids it);
  generating renditions on demand (more code, first view is slow); Cloudflare R2 (stakeholder
  chose the volume; switching later is a Django `STORAGES` setting change).

## 7. Rate limiting

- **Decision**:
  - **Admin login**: django-axes, lockout per client IP (`AXES_LOCKOUT_PARAMETERS = ["ip_address"]`)
    after 10 failures, for 15 minutes. Per IP (not username + IP) so rotating usernames from one
    IP can't bypass it (constitution IV). Setting names to be confirmed against the django-axes
    9.1 docs in T018.
  - **Failed link lookups**: own limiter in `links/ratelimit.py` using Django's **database cache
    backend** (`createcachetable`, shared by all gunicorn workers). More than 20 unknown-code
    requests from one IP within 10 minutes → HTTP 429 for the rest of the window. Only failed
    lookups count; valid links and redirects never do. The limit is also only *checked* on
    unknown codes, so a blocked IP can still open real links (clients behind a shared mobile
    carrier or office IP are never locked out by someone else's guesses).
  - Client IP read from `X-Forwarded-For` honoring `TRUSTED_PROXY_HOPS`. **Railway: 2** (verified in
    T051, 2026-12-16): the edge drops any client-sent `X-Forwarded-For` and sends
    `<client>, <edge IP>`, so the client is the 2nd entry from the end. With 1 the app saw the
    edge IP (shared by many visitors, varies per request). A wrong value makes every visitor look like the same
    IP, which would let one lockout hit everyone.
- **Rationale**: per-process memory caches don't work across gunicorn workers; the DB cache
  needs no extra service (constitution I). With 31⁸ ≈ 8.5 × 10¹¹ codes and at most 20 misses
  per 10 minutes per IP, guessing is impractical.
- **Alternatives considered**: django-ratelimit (stale, §2); Redis (forbidden by constitution I
  without justification).

## 8. Link codes and URLs

- **Decision**:
  - Code alphabet: `abcdefghjkmnpqrstuvwxyz23456789` (31 characters: no `0`, `o`, `1`, `l`, `i`),
    8 characters, generated with `secrets.choice`. Unique DB constraint; regenerate on the
    (astronomically rare) collision.
  - Name part: `django.utils.text.slugify(client_label)`. It normalizes accents and `ñ`
    (`Zapatería Núñez` → `zapateria-nunez`). Truncated to 50 characters at a hyphen boundary.
    If it ends up empty (label made only of symbols), the URL is just `/c/<code>`.
  - Routing: one `re_path` that captures an optional `<name>-` prefix and the final 8-character
    code. Lookup by code only. If the name part isn't the current one, or is missing →
    **301** to the canonical URL.
- **Rationale**: matches spec FR-005. Lookup by code means renames never break shared links.
- **Note**: the spec's wording ("excludes `0`/`o`, `1`/`l`/`i`") gives 31 characters, not the 32
  quoted in early discussion. Entropy is ~39.6 bits instead of 40; it makes no practical difference.

## 9. Pricing, rounding and display

- **Decision**:
  - `catalog/pricing.py::final_price(base: Decimal, discount_pct: Decimal) -> Decimal` computes
    `base * (100 - discount_pct) / 100` and quantizes to `Decimal("0.01")` with `ROUND_HALF_UP`.
    It's the only place prices are computed (constitution II).
  - Model fields: `base_price = DecimalField(max_digits=12, decimal_places=2)`,
    `discount_pct = DecimalField(max_digits=5, decimal_places=2)` with validators `[0, 60]`.
    A form `DecimalField` with `decimal_places=2` already rejects a third decimal.
  - Display: a custom template filter `ars` renders `$ 48.237,51` (dot for thousands, comma for
    decimals, always 2 decimals). It doesn't rely on Django's locale formatting, so the output is
    deterministic and easy to test.
- **Alternatives considered**: integer centavos (fine too, but `Decimal` matches Django's form
  validation and the 2-decimal discount); Django l10n formatting (output depends on settings).

## 10. Client page front end

- **Decision**: one Django template plus one hand-written CSS file (`static/public/catalog.css`,
  CSS custom properties, mobile-first grid). Zero JavaScript in the MVP. Images use
  `loading="lazy"`, explicit `width`/`height` to prevent layout shift, and the 480 px rendition
  in cards.
- **Rationale**: constitution III (readable without JS) and I (no build step). The future
  WhatsApp cart adds a small script (e.g., Alpine.js from a pinned file) on top.
- **Alternatives considered**: Tailwind via its standalone CLI (adds a build step for one
  page); Tailwind via CDN (not suitable for production).

## 11. Caching, SEO and WhatsApp previews

- **Decision**:
  - Link pages (all states): `Cache-Control: no-store`, `X-Robots-Tag: noindex, nofollow`,
    `<meta name="robots" content="noindex">`, `Referrer-Policy: no-referrer`.
  - Active links include Open Graph tags: `og:title` = "Catálogo para {client}",
    `og:description` = "{n} productos", `og:image` = absolute URL of the first available
    product's 1200 px cover. Absolute URLs come from the `SITE_URL` environment variable.
  - Unavailable and not-found pages use only generic Open Graph tags (site name), never the
    client's name or products.
  - No `robots.txt` disallow, so link-preview crawlers can still fetch the page; `noindex`
    keeps it out of search engines.
- **Rationale**: prices must never be served stale (FR-008). A branded WhatsApp preview is what
  makes the link look legitimate (stakeholder concern).

## 12. Link states and HTTP responses

- **Decision**: state precedence is **deactivated > expired > active**. Expired means
  `timezone.localdate() > expires_on`, with `TIME_ZONE = "America/Argentina/Buenos_Aires"` and
  `USE_TZ = True`. Responses: active → 200; deactivated/expired → **410** with the "link no
  longer available" page; unknown code → **404**; over the failed-lookup limit → **429**.
- **Rationale**: 410 tells crawlers and caches the page is permanently gone, and it's distinct
  from "never existed" for tests and logs.

## 13. Product order inside a link

- **Decision**: `LinkItem.position` (integer, set in the admin inline). Public order: available
  products by `position`, then unavailable products by `position` (FR-012).
- **Rationale**: the spec says where unavailable products go but not how to order available
  ones. Admin-defined order lets the rep put featured products first. If Unfold's sortable
  inline works with this field, the admin gets drag-and-drop; otherwise it's a number field.

## 14. Admin accounts and password recovery

- **Decision**: both admins are created with `createsuperuser` through `railway ssh` (or
  `railway run`). Passwords are reset with `manage.py changepassword`. No email-based reset and
  no email sending in the MVP.
- **Rationale**: constitution IV (CLI-only accounts). Email would add an SMTP provider for a
  flow two people use maybe once a year.
- **Alternatives considered**: Django's password-reset-by-email views (needs email setup).

## 15. Configuration and observability

- **Decision**: all settings from environment variables: `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`,
  `CSRF_TRUSTED_ORIGINS`, `SITE_URL`, `SITE_NAME`, `DATA_DIR`, `TRUSTED_PROXY_HOPS`, Litestream
  bucket settings. Documented in `.env.example`. Logs go to stdout in plain text (Railway
  collects them). `/healthz` returns 200 after a trivial DB query.
- **Rationale**: twelve-factor config, consistent with the single-image deploy.

## 16. Concurrent edits by the two admins

- **Decision**: last save wins (Django admin default). No locking.
- **Rationale**: two people, rare overlap; noted as low impact during `/speckit-clarify`.

## 17. Package management

- **Decision**: `uv` with `pyproject.toml` + `uv.lock`; the Dockerfile installs from the lockfile
  (`uv sync --frozen --no-dev`). Locally: `brew install uv`.
- **Rationale**: one lockfile for exact, reproducible versions (constitution: pinned versions);
  fast installs.
- **Alternatives considered**: pip + requirements.txt (no lockfile with hashes by default); Poetry
  (slower, heavier).
