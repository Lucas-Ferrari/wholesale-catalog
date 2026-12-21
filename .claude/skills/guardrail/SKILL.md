---
name: guardrail
description: Turn an agent mistake into a deterministic check (API change, lint rule or architecture test) so it cannot happen again. Use when the user corrects an agent, a review finds a repeated mistake, or the user types /guardrail.
argument-hint: <description of the mistake>
---

# Guardrail: turn a correction into a check

Mistake to prevent: **$ARGUMENTS**

If that is empty or too vague to write a failing example for, ask for one concrete example.

**Never add a line to `CLAUDE.md`.** It only shrinks: a rule belongs in code.

## 1. Find every occurrence

Name the bad pattern precisely (what is written, where, and what should be written instead).
Search the whole repo for it, including variants: aliases, other import paths, tests,
templates. List each hit as `file:line`.

## 2. Choose the strongest layer that works

Take the first one that can catch the pattern. Say why any stronger one was rejected.

1. **API change**: make the mistake impossible or a type error (raise in the method, one shared
   decorator or function, a narrower type that `mypy` checks).
2. **Lint rule**: in `pyproject.toml`, a ruff `banned-api` entry or rule code, or an
   `import-linter` contract for module boundaries.
3. **Architecture test**: a test in `tests/architecture/` (AST scan, model or URL walk). Use it
   when the rule needs project knowledge a linter does not have.
4. **Prose**: last resort, only when no check can express the rule. Put it in the relevant
   skill, never in `CLAUDE.md`, and tell the user why it could not be a check.

A new dependency needs the user's approval and a justification in the plan.

## 3. Write the check

The failure message is read by an agent with no other context. It must say what is wrong, what
to do instead (name the exact function, field or decorator), and end with "Fix the root cause."

```python
assert not offenders, (
    f"float() on money in {offenders}. Use Decimal (see catalog/pricing.py). Fix the root cause."
)
```

## 4. Prove it fails

Add the bad pattern (or use an existing occurrence), run the check, and keep the output:

- ruff: `uv run ruff check <file>`
- imports: `uv run lint-imports`
- types: `uv run mypy .`
- tests: `uv run pytest tests/architecture -q`

A check that never failed proves nothing. For an AST or walk test, also assert that it scanned
something, so a renamed directory cannot make it pass silently. Remove the planted example.

## 5. Clean existing occurrences

Fix every hit from step 1. No blanket ignores or allowlists. A genuine exception gets a
targeted ignore with its reason on the same line.

## 6. Verify and commit

Run `uv run ruff check .`, `uv run mypy .`, `uv run lint-imports` and `uv run pytest`; all must
pass. Commit with Conventional Commits (for example `test(arch): forbid float() on money`),
then open a PR with the failing output from step 4 and the passing output from this step,
unless you were told not to push.

Report: the layer chosen and why, the occurrences fixed, both outputs, and anything the check
does **not** catch.
