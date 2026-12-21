# Wholesale Catalog Constitution

## Core Principles

### I. Simple Monolith First

- The system MUST be a single Django project, deployed as a single container image running
  one web process, backed by a single SQLite database in WAL mode.
- A separate SPA, API service, message broker, cache server (e.g., Redis), or second database
  MUST NOT be introduced unless the feature plan justifies it in its Complexity Tracking table
  and no simpler option meets the requirement.
- Background work, when needed, MUST use a database-backed mechanism inside the same project.
- The deployed application MUST run within 512 MB of RAM on a single small instance.

Rationale: two administrators and low traffic do not justify distributed infrastructure. Every
extra moving part adds hosting cost and maintenance load with no user-visible benefit.

### II. Money Is Exact

- All monetary amounts and discount percentages MUST use decimal types (`Decimal` in Python,
  `DecimalField` in models). Floating point MUST NOT be used for money anywhere.
- Amounts MUST be stored with 2 decimal places; rounding MUST be round-half-up to 2 places.
- Every stored amount MUST carry its currency (ISO 4217 code), even while only ARS is used.
- Derived prices (e.g., a discounted price on a client link) MUST be computed at request time
  from the current base price and MUST NOT be persisted.
- Pricing logic MUST live in one place (a single domain function/module) reused by every view.

Rationale: price errors break commercial trust, and base price changes must propagate to every
client link immediately.

### III. Django Admin for Operators, Custom Pages for Clients

- Administrator features MUST be built with the Django admin (themed with Unfold) first:
  ModelAdmin, inlines, filters, actions and validators. A custom admin view is allowed only when
  the admin cannot express the workflow, and the plan MUST say why.
- Public client pages MUST be server-rendered Django templates, independent from the admin, and
  designed mobile-first. JavaScript is allowed only as progressive enhancement: the product
  catalog MUST be readable with JavaScript disabled.
- Public pages MUST NOT load admin assets or expose admin URLs.

Rationale: the admin provides auth, CRUD, uploads and validation for free, which keeps
maintenance low. The client view is the sales surface and needs full design freedom.

### IV. Secure Public Links by Default

- Public routes MUST be read-only: no unauthenticated endpoint may create, modify or delete data.
- Client link codes MUST be randomly generated (8 lowercase characters from an alphabet without
  visually ambiguous characters) using a cryptographically secure generator, and MUST be immutable.
- Failed link lookups and admin login attempts MUST be rate-limited per client IP.
- Public link pages MUST send `X-Robots-Tag: noindex` (plus a `noindex` meta tag) and
  `Referrer-Policy: no-referrer`, and MUST NOT be cached in a way that serves stale prices.
- Administrator accounts MUST only be created via management commands; there MUST be no public
  sign-up.
- Secrets MUST come from environment variables and MUST NOT be committed.
- Uploaded files MUST be validated for type and size; original uploads MUST NOT be served
  publicly.

Rationale: links are shared via WhatsApp without login, so the link code and rate limiting are
the only barrier protecting other clients' prices and discounts.

### V. Tested Business Rules

- The following MUST be covered by automated tests (pytest + pytest-django) before a feature is
  considered done: price and discount calculation and rounding, discount validation boundaries,
  link access states (active, expired, deactivated, not found), product status lifecycle and its
  effect on client links, and link URL resolution and redirects.
- Tests MUST pass before code is merged into `main`.
- Bug fixes in these areas MUST add a test that reproduces the bug.

Rationale: these rules are where silent regressions cost money or leak data; the rest of the
app is mostly framework-provided.

### VI. Human-Confirmed Data Imports

- Any bulk data import (Excel, PDF, LLM-assisted extraction, or other sources) MUST go through
  a staging step: parse → stage rows → show a preview of changes (new products, price changes)
  → explicit administrator confirmation → apply.
- Imports MUST NOT write directly to the catalog without that confirmation.
- Each source format MUST be implemented as a parser behind one shared interface that produces
  the same staged-row structure.

Rationale: supplier files are messy and extraction (especially from PDFs) is error-prone. A
human check prevents wrong prices from reaching clients.

## Technology & Operations Constraints

- Stack: Python, Django, django-unfold, SQLite (WAL mode). Exact versions MUST be pinned in the
  feature plan after verifying the current stable releases.
- Backups: the SQLite database MUST be continuously replicated off-server (Litestream to object
  storage), and the restore procedure MUST be documented.
- Images: the system MUST generate optimized web versions (WebP) of every uploaded image and
  serve only those to clients.
- Time: timestamps MUST be stored in UTC and displayed in `America/Argentina/Buenos_Aires`.
- Locale: user-facing text is Spanish (Argentina); prices MUST be formatted for `es-AR`
  (e.g., `$ 48.237,51`).
- Dependencies: each new third-party dependency MUST be justified in the plan; prefer the
  Django standard library and its built-in features.
- Deployment: one Dockerfile producing one image; configuration via environment variables only.

## Development Workflow

- Every change MUST start from a Spec Kit specification (`/speckit-specify` or an existing
  `specs/NNN-*/spec.md`), followed by a plan and tasks before implementation.
- Every plan MUST pass the Constitution Check gate; any violation MUST be recorded and justified
  in the plan's Complexity Tracking table.
- Database migrations MUST be committed with the code that needs them and reviewed; a migration
  that drops or rewrites data MUST NOT run without a verified backup.
- Commits MUST follow Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`, ...).

## Governance

- This constitution supersedes other project conventions; where they conflict, this document
  wins.
- Amendments are made by editing this file in a dedicated commit that explains the change and
  bumps the version: MAJOR for removing or redefining a principle, MINOR for adding a principle
  or materially expanding guidance, PATCH for clarifications and wording.
- Each feature plan and each code review MUST check compliance with these principles.
- Runtime development guidance for agents lives in `CLAUDE.md` and MUST NOT contradict this
  constitution.

**Version**: 1.0.0 | **Ratified**: 2026-12-16 | **Last Amended**: 2026-12-16
