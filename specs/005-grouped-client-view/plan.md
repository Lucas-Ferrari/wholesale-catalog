# Implementation Plan: Grouped Client Catalog Page

**Spec**: [spec.md](spec.md) | **Date**: 2026-12-21

## Summary

The link view groups the cards it already builds by (brand, category) and renders one of three pages from
the same URL, chosen by the query string. No model, migration, dependency or JavaScript.

## URLs (extends contracts/public-routes.md § GET /c/...)

| Query on `/c/<name>-<code>/` | Two or more groups | One group (or none) |
|---|---|---|
| none | group cards | products |
| `?ver=todo` | all products, one heading per group | products |
| `?marca=<brand>&linea=<category>` in the link | that group's products | products |
| anything else | group cards | products |

All are 200 with the same headers. State checks, 410, 404 and 429 are decided before the query is read.
The 301 to the canonical path keeps the query string.

Exact stored values go in the query (`urlencode`), not slugs: two different names can share a slug.

## Design

- `links/views.py`: `Group` dataclass (brand, line, cards); `_groups(cards)`; `link_detail` picks the
  mode. `_cards` and its ordering are unchanged, so order inside a group is inherited.
- Templates: `link_detail.html` (the three modes), `_product_card.html`, `_group_card.html`. Product names
  are `h3` under group headings in "Ver todo", `h2` elsewhere. The back link sits in the sticky header so
  it stays reachable in long lists.
- Page weight: `django.views.decorators.gzip.gzip_page` on the link view (standard library of Django,
  includes its BREACH mitigation; the public pages carry no CSRF token or other secret). Images stay
  lazy-loaded.
- Queries: unchanged (link, items with products, images), independent of product count.
- `seed_demo`: several brands and lines, plus a second link with a single group.
- `verify-ui`: prices now live on the product pages, so the script reads `?ver=todo` and checks the card
  screen and one group.

## Constitution Check

| Principle | Result |
|---|---|
| I. Simple monolith | PASS: no new dependency or service |
| II. Money is exact | PASS: cards still come from `final_price`; nothing stored |
| III. Admin / custom pages | PASS: server-rendered, no JavaScript |
| IV. Secure public links | PASS: same route, decorator, headers and rate limit |
| V. Tested business rules | PASS: tests for each mode, redirect with query, query count |
| VI. Imports | N/A |

No violations; no Complexity Tracking entries.
