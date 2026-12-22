---
name: verify-ui
description: Verify the public client link page in the running app (mobile width, no-JavaScript, es-AR prices, privacy headers, screenshots) and report evidence. Use after changing views, templates, CSS, pricing, price formatting or link state, and before opening a PR that touches them.
---

# verify-ui

Run every step from the repo root, in order. Don't skip a step silently: a step you couldn't do
is reported as `NOT RUN` with the reason.

If a check fails, **fix the root cause** in the app code and rerun from step 3. Never edit the
check, the demo data or the expected values to make it pass.

## 1. Prepare

```bash
uv sync
test -f .env || cp .env.example .env    # local only; .env is gitignored
uv run --env-file .env python manage.py migrate
uv run --env-file .env python manage.py createcachetable
```

`.env` must have `DEBUG=true`, or the CSS is not served.

## 2. Seed demo data

```bash
uv run --env-file .env python manage.py seed_demo          # note the "Cliente Demo" path: this is OLD
uv run --env-file .env python manage.py seed_demo --reset  # note both new paths
```

`--reset` soft-deletes earlier demo data and deactivates the OLD link, which gives you a real
410 case. Run this only against a local database. Keep the `/c/...` paths: NEW is "Cliente Demo"
(several brands and lines), SINGLE is "Cliente Demo Una Línea" (one group).

## 3. Start the server

Pick a free port (other worktrees may hold 8000): `lsof -nP -iTCP:8000 -sTCP:LISTEN`.
Run in the background, and remember to stop it in step 7:

```bash
uv run --env-file .env python manage.py runserver 127.0.0.1:8000
```

`BASE=http://127.0.0.1:8000`. Check it: `curl -s $BASE/healthz` prints `ok`. If the port was
already taken you would be testing another worktree's code, so confirm your server started.

## 4. Headers and HTML checks

```bash
curl -sI "$BASE<NEW path>"    # paste this output into the report
curl -sI "$BASE<OLD path>"
python3 .claude/skills/verify-ui/check_public_page.py "$BASE<NEW path>" --single "$BASE<SINGLE path>" --gone "$BASE<OLD path>"
```

The script covers JavaScript-disabled reading: it fetches the page without running any script
and requires the prices in the server HTML, no inline handlers and no script besides the two theme
scripts. It also checks that the factory name is shown and its contact and notes are not.

## 5. Look at it in Orca's built-in browser (mobile width)

Command reference: `orca skills get orca-cli --reference references/browser.md`.

```bash
orca tab create --url "$BASE<NEW path>" --json        # keep result.browserPageId as PAGE
orca viewport --page $PAGE --width 390 --height 844 --scale 3 --mobile --json
orca reload --page $PAGE --json
orca eval --page $PAGE --expression 'JSON.stringify({w: innerWidth, overflow: document.documentElement.scrollWidth > innerWidth, scripts: document.scripts.length, images: [...document.images].filter(i => i.complete && i.naturalWidth).length})' --json
orca screenshot --page $PAGE --json                                  # card screen
orca goto --page $PAGE --url "$BASE<NEW path>?ver=todo" --json
orca full-screenshot --page $PAGE --json                             # "Ver todo"
orca goto --page $PAGE --url "$BASE<NEW path>" --json
orca eval --page $PAGE --expression 'document.querySelector("a.group-card").click()' --json
orca screenshot --page $PAGE --json                                  # one group, with "Volver"
orca goto --page $PAGE --url "$BASE<SINGLE path>" --json
orca screenshot --page $PAGE --json                                  # single group
orca goto --page $PAGE --url "$BASE<OLD path>" --json
orca screenshot --page $PAGE --json
```

Expect `w` 390, `overflow` false, `scripts` 2 (the theme scripts). Images load lazily, so `images` is at least 1.
Run the same `eval` on the "Ver todo" page.

Then dark mode: press the header toggle and repeat the card screen, "Ver todo", one group and
the product detail:

```bash
orca goto --page $PAGE --url "$BASE<NEW path>" --json
orca eval --page $PAGE --expression 'document.querySelector("[data-theme-toggle]").click(); document.documentElement.dataset.theme' --json   # "dark"
orca screenshot --page $PAGE --json
orca goto --page $PAGE --url "$BASE<NEW path>?ver=todo" --json
orca eval --page $PAGE --expression 'document.querySelector("button.card__open").click()' --json
orca screenshot --page $PAGE --json                                  # product detail
```

**Open each screenshot and look at it**: a tidy grid, one card per group on the card screen, one
heading per group in "Ver todo", final price larger than the struck-through base price, discount badge, images drawn, nothing clipped. The 410 page
shows no products or prices.

Orca's browser can't turn JavaScript off. Report the no-JS result from step 4; don't claim the browser ran with JavaScript disabled.

## 6. Save the screenshots

Each screenshot command returns `result.path`, a temporary PNG that expires. Copy them to
`data/verify-ui/` (gitignored) as `cards-mobile.png`, `all-full.png`, `group-mobile.png`,
`single-mobile.png`, `gone-mobile.png`, and the dark ones as `*-dark.png`.
The full-page PNG can be at device scale (twice as wide as the viewport); that is expected.

## 7. Clean up

```bash
orca viewport --page $PAGE --reset --json
orca tab close --page $PAGE --json
```

Stop the server you started.

## 8. Report

Use exactly this format (in your reply and in the PR description):

```markdown
## verify-ui report
- Commit: <git rev-parse --short HEAD> (<clean | uncommitted changes>)
- Date: <YYYY-MM-DD>
- Result: PASS | FAIL | PARTIAL
- Server: <BASE>

| Check | Result | Evidence |
|---|---|---|
| check_public_page.py | PASS/FAIL | <n> passed, <n> failed |
| curl -I active link | PASS/FAIL | status and the three privacy headers |
| curl -I deactivated link | PASS/FAIL | status |
| Mobile 390px, no horizontal scroll | PASS/FAIL | eval output |
| No JavaScript | PASS/FAIL | only theme scripts; prices in server HTML |
| Factory name shown, contact and notes hidden | PASS/FAIL | script output |
| es-AR prices | PASS/FAIL | e.g. `$ 48.237,50` → `$ 41.001,88` |
| Visual review | PASS/FAIL | one sentence on what you saw |

Screenshots: <paths>
Not run: <steps and why, or "none">

<details><summary>Raw output</summary>

(script output and curl -I output)

</details>
```
