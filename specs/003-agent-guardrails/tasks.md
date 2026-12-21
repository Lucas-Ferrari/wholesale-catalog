---
description: "Task list for Agent Guardrails & Software Factory"
---

# Tasks: Agent Guardrails & Software Factory

**Input**: [spec.md](spec.md), [plan.md](plan.md)

Each worker owns only its listed files. Anything outside them goes back to the Lead.

## Phase 0: Setup (Lead)

- [X] T001 Create branch `003-agent-guardrails`, add dev deps (ruff, mypy, django-stubs, import-linter, hypothesis) with `uv add --dev`, write spec/plan/tasks

## Phase 1: Static analysis (Worker 1, US1)

- [X] T010 [P] [US1] Configure `[tool.ruff]` in `pyproject.toml` (target py314; rule sets E, F, I, B, UP, DJ, S, flake8-tidy-imports) with `banned-api` entries for `django.db.models.FloatField` and `django.forms.FloatField`, each with a message pointing to `DecimalField` / `catalog.pricing.final_price`
- [X] T011 [US1] Fix ruff findings in source and tests (keep changes mechanical; `# noqa` only with a reason)
- [X] T012 [P] [US1] Configure `[tool.mypy]` + `[tool.django-stubs]` and make `uv run mypy .` pass (targeted ignores allowed for third-party gaps only)
- [X] T013 [P] [US1] Configure `[tool.importlinter]` contracts: `catalog` must not import `links`; `config` is not imported by apps except via settings; make `uv run lint-imports` pass

## Phase 2: Architecture tests & design-away (Worker 2, US1)

- [X] T020 [P] [US1] `tests/architecture/test_money.py`: AST scan of `catalog/` and `links/` fails on `float(` calls, float literals in arithmetic with prices, or `FloatField`; only `catalog/pricing.py` may define price computation (`final_price`)
- [X] T021 [P] [US1] `tests/architecture/test_no_stored_prices.py`: no model field holding a derived price (only `Product.base_price` and `LinkItem.discount_pct` allowed)
- [X] T022 [US1] Make product deletion impossible: `Product.delete()` and the `Product` queryset/manager `delete()` raise with a message pointing to `status="deleted"`; remove the admin delete action and delete permission; add tests
- [X] T023 [US1] Put public-response headers (`Cache-Control: no-store`, `X-Robots-Tag: noindex`, `Referrer-Policy: no-referrer`) in one decorator used by every public view, replacing per-view code in `links/views.py`
- [X] T024 [P] [US1] `tests/architecture/test_public_routes.py`: walk every public URL pattern; assert `require_safe` + the header decorator; POST/PUT/PATCH/DELETE return 405
- [X] T025 [P] [US1] `tests/architecture/test_admin_registry.py`: `User` and `Group` are not registered

## Phase 3: Verification (Worker 3, US2)

- [ ] T030 [P] [US2] `tests/property/test_pricing_props.py` (hypothesis): `Decimal`, 2 dp, 0 ≤ result ≤ base, 0 % = base, half-up matches `Decimal.quantize(ROUND_HALF_UP)`
- [ ] T031 [P] [US2] `tests/property/test_link_state_props.py` (hypothesis): every combination of expiry / active flag / product status maps to exactly one access state, matching the spec
- [ ] T032 [P] [US2] `docs/feature-map.md`: every user-facing feature (public link page states, admin screens), with URL and the test that covers it
- [ ] T033 [US2] `.claude/skills/verify-ui/SKILL.md` (+ a small management command or script if needed): seed data, run server, check the public page in Orca's built-in browser at mobile width with JS disabled, verify price format and headers, save screenshots, report evidence
- [ ] T034 [P] [US2] `.github/pull_request_template.md` asking for test output, screenshots, and which guardrails the change touches

## Phase 4: Loop & factory (Worker 4, US3)

- [ ] T040 [P] [US3] `.github/workflows/ci.yml`: uv (locked) on Python 3.14; `ruff check`, `mypy .`, `lint-imports`, `pytest`; on PRs and pushes to `main`
- [ ] T041 [P] [US3] `.claude/settings.json` hooks: PostToolUse (Edit/Write on `*.py`) → `uv run ruff check --fix <file>`; Stop → fast checks, reporting failures back to the agent. Hook scripts in `.claude/hooks/`
- [ ] T042 [P] [US3] `.claude/skills/guardrail/SKILL.md`: given an agent mistake, add a ruff rule / architecture test / API change (never a CLAUDE.md line), clean existing occurrences, open a PR
- [ ] T043 [P] [US3] `docs/agent-factory.md`: how to fan out Spec Kit `[P]` tasks to Orca workers, the correction loop, `orca automations create … --disabled` commands for "Nightly UI fuzz" and "Weekly garden", revert-rate metric command
- [ ] T044 [P] [US3] `scripts/revert_rate.sh`: revert commits vs merged PRs over a window

## Phase 5: Integration (Lead)

- [ ] T050 Merge worker branches into `003-agent-guardrails`, resolve conflicts, run every check
- [ ] T051 Trim `CLAUDE.md` "Rules that are easy to break" to pointers at the checks that now enforce them
