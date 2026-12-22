# wholesale-catalog: agent guide

**The rules live in `.specify/memory/constitution.md`.** This file never overrides it.
Feature docs: `specs/001-wholesale-catalog-mvp/` and `specs/002-fabricas-modo-oscuro/` (spec, plan,
research, data model, contracts, tasks).

## Commands

```bash
uv sync                                   # install (Python 3.14, versions from uv.lock)
uv run pytest                             # all tests (required before merging, constitution V)
uv run ruff check . && uv run ruff format --check . && uv run mypy . && uv run lint-imports   # same as CI
uv run --env-file .env python manage.py runserver
uv run --env-file .env python manage.py makemigrations
```

There is no JS/CSS build step. Don't add one without a plan justification (constitution I).

## Layout

```text
config/        settings (env vars only), urls, wsgi
catalog/       Factory, Product, ProductImage, pricing.py (ONLY price function), images.py, admin
links/         ClientLink, LinkItem, codes.py, ratelimit.py, public views + templates, admin
static/public/ client page CSS (hand-written) + theme.js (dark-mode toggle)
tests/         unit/, integration/, architecture/ (rule checks), property/ (hypothesis); fixtures in conftest.py
docs/          feature-map.md (feature names + covering tests), agent-factory.md (Orca workers, automations)
```

## Rules

Most rules are enforced by checks, not prose. Their failure messages say what to do. Fix the cause and
don't silence the check. Hooks in `.claude/settings.json` run ruff after each edit and the fast
checks when you stop.

| Rule | Enforced by |
|---|---|
| Money is `Decimal`, prices only via `catalog.pricing.final_price`, never stored | ruff `banned-api`, `tests/architecture/test_money.py`, `test_no_stored_prices.py`, `tests/property/` |
| Products are never physically deleted | `Product.delete()` raises; `tests/unit/test_product_deletion.py` |
| Public views: GET/HEAD only (else 405, so `csrf_exempt`), `no-store` / `noindex` / `no-referrer` | `@links.http.public_response`; `tests/architecture/test_public_routes.py` |
| A factory's name is the brand and is public; its contact, notes and other fields never are | `tests/integration/test_public_factory_leak.py` |
| No user-visible string says "final" (the base price is the list price) | `tests/integration/test_no_final_wording.py` |
| User/Group admin screens stay unregistered | `tests/architecture/test_admin_registry.py` |
| `catalog` never imports `links` | import-linter (`pyproject.toml`) |

Still prose (no check yet, so turn a repeated mistake into one with `/guardrail`, not a new line here):

- Only unknown link codes are rate-limited. Existing links are never blocked (`tests/integration/test_ratelimit.py`).
- Admin accounts: `createsuperuser` / `changepassword` only.
- Factory name uniqueness goes through `Factory.name_key` / `factory_key()` (case/Unicode-insensitive),
  never a plain `name` lookup.
- Public pages keep JS as progressive enhancement only: the inline theme script in
  `base_public.html` and `static/public/theme.js`, no build step; the catalog works without JS.
- New dependencies need a justification in the plan.
- Conventional Commits.
- After changing views, templates, CSS or pricing, run `/verify-ui` and attach its report to the PR.
