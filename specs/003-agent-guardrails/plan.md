# Implementation Plan: Agent Guardrails & Software Factory

**Branch**: `003-agent-guardrails` | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

## Summary

Add dev-only tooling (lint, types, import boundaries, property tests), architecture tests in
`tests/architecture/`, two small design changes (product deletion impossible, one shared
public-response decorator), CI, Claude Code hooks and skills, and Orca automation docs. Four
Orca workers build it in parallel. Each owns separate files.

## Technical Context

Python 3.14, Django 6.1, pytest 9 + pytest-django. No change to runtime dependencies, the
container image or the database schema. No migrations.

## Constitution Check

| Principle | Status |
|---|---|
| I. Simple monolith | ✅ No new services. CI runs on GitHub Actions, outside the deployed app. |
| II. Money is exact | ✅ Strengthened: float ban + property tests on `final_price`. |
| III. Admin for operators | ✅ Admin delete action removed for `Product` (soft-delete only, as before). |
| IV. Secure public links | ✅ Strengthened: headers and GET/HEAD-only enforced by tests. |
| V. Tested business rules | ✅ Strengthened: CI makes "tests pass before merge" enforceable. |
| VI. Human-confirmed imports | n/a |
| Dependencies justified | See Complexity Tracking. All are in the `dev` group and are not shipped. |

## Complexity Tracking (new dependencies, dev group only)

| Dependency | Why | Simpler option rejected because |
|---|---|---|
| `ruff` | Lint + `banned-api` rules (e.g. `FloatField`) with agent-readable messages | Pure pytest AST tests can't give editor and hook feedback in milliseconds |
| `mypy` + `django-stubs` | Catches type misuse (e.g. float passed where `Decimal` expected) | No stdlib type checker |
| `import-linter` | Enforces module boundaries (`catalog` ↛ `links`) declaratively | Hand-written import graph tests are harder to read and maintain |
| `hypothesis` | Property-based tests for pricing and link state | Example tests only cover the cases someone thought of |

Versions are resolved by `uv add --dev` on 2026-12-21 and locked in `uv.lock`.

## Source Code (new or changed)

```text
pyproject.toml                 [tool.ruff], [tool.mypy], [tool.django-stubs], [tool.importlinter]   (W1)
catalog/models.py, admin.py    Product.delete() / queryset delete raise; no delete action           (W2)
links/views.py (+ helper)      one public-response decorator for headers                            (W2)
tests/architecture/            float ban, price storage, public routes, admin registry              (W2)
tests/property/                hypothesis tests for pricing and link state                          (W3)
.claude/skills/verify-ui/      runtime verification skill                                           (W3)
docs/feature-map.md            feature vocabulary                                                   (W3)
.github/pull_request_template.md                                                                    (W3)
.github/workflows/ci.yml       CI                                                                   (W4)
.claude/settings.json          hooks                                                                (W4)
.claude/skills/guardrail/      correction → check skill                                             (W4)
docs/agent-factory.md          Orca factory runbook + automation commands                           (W4)
CLAUDE.md                      trimmed after merge                                                  (Lead)
```
