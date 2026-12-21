# Feature Specification: Agent Guardrails & Software Factory

**Feature Branch**: `003-agent-guardrails`
**Created**: 2026-12-21
**Status**: Draft
**Input**: Apply the "trust pyramid" from Lauren Tan's talk *All Code Is Slop (Except Mine)* to this
repo. Turn the prose rules agents follow into deterministic checks, add verification, and run
parallel agents through Orca on top of that.

## Context

Coding agents (Claude, Codex, …) write most changes in this repo. Today the rules that protect
money, public links and the product lifecycle are mostly prose in `CLAUDE.md`. The repo has no CI,
no linter and no type checker. A rule that lives only in prose gets broken eventually. A rule that
is a failing check or an API that can't be misused does not.

Trust pyramid, from most to least trustworthy:

1. **Codebase design & deterministic checks**: types, lint rules, import boundaries,
   architecture tests, CI.
2. **Verification**: property-based tests, runtime checks of the real app (screenshots,
   headers).
3. **Prose**: `CLAUDE.md`, skills. This is the fallback layer and should shrink over time.

## User Stories

### US1: Agents can't break the money and safety rules (P1)

As the maintainer, I want every "easy to break" rule in `CLAUDE.md` enforced by a check that
fails `uv run pytest` or the lint step. Then an agent that breaks a rule finds out before I do.

**Acceptance**:
1. Adding a `FloatField` or a `float(...)` call in `catalog/` or `links/` fails a check, and the
   message tells the agent what to use instead.
2. Calling `.delete()` on a `Product` or a `Product` queryset raises. The admin offers no delete.
3. A new public view without `require_safe`, or without the `no-store` / `noindex` /
   `no-referrer` headers, fails a test.
4. Registering `User` or `Group` in the admin fails a test.
5. `catalog` importing from `links` fails `lint-imports`.
6. `ruff check`, `mypy` and `lint-imports` pass on the current code.

### US2: Verification produces evidence (P2)

As the reviewer, I want property-based tests for pricing and link state, and a runtime
verification skill that produces screenshots and header checks. Then I review evidence, not every
line of code.

**Acceptance**:
1. Hypothesis tests cover `final_price` for any valid input: `Decimal` result, 2 decimal
   places, never negative, never above the base price, round-half-up.
2. Hypothesis tests cover link access state: every combination maps to exactly one state.
3. `.claude/skills/verify-ui/` starts the app with seed data and checks the public page at mobile
   width with JavaScript disabled (price format `$ 48.237,51`, headers), saving screenshots.
4. `docs/feature-map.md` names every user-facing feature.
5. The PR template asks for evidence (test output, screenshots).

### US3: The loop is enforced and automated (P3)

As the maintainer, I want CI, editor hooks and Orca automations. Then checks run without anyone
remembering to run them, and every agent correction becomes a new check.

**Acceptance**:
1. A GitHub Actions workflow runs ruff, mypy, lint-imports and pytest on every PR and on `main`.
2. Claude Code hooks run ruff on edited Python files and run the fast checks when the agent
   stops.
3. A `/guardrail` skill turns a described agent mistake into a check, not prose.
4. Orca automation definitions for a nightly UI fuzz pass and a weekly "garden" pass are
   documented. They are created disabled.
5. `CLAUDE.md` loses each rule that is now enforced and points to the check instead.

## Out of Scope

- Formal verification (TLA+, Lean). It costs too much for a two-admin app.
- Auto-merging agent PRs. Revisit once CI has been green on `main` for a while.
- Any runtime dependency or change to production behaviour, except `Product.delete()`
  raising and the delete action being removed.
