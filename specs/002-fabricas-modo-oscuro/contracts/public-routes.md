# Contract: Public HTTP Routes — delta vs 001

Changes to [001 contracts/public-routes.md](../../001-wholesale-catalog-mvp/contracts/public-routes.md).
Routes, methods (GET/HEAD only, others 405), status codes, check order, rate limiting, headers
(`Cache-Control: no-store`, `X-Robots-Tag: noindex, nofollow`, `Referrer-Policy: no-referrer`),
Open Graph tags and `/media/r/`, `/healthz` are **unchanged**. No route is added (FR-216).

## Factory never exposed (FR-208, SC-204)

Applies to every public response: `/c/...` in all outcomes (200, 301, 410, 404, 429), the
generic 404 for any other path, `/media/r/...` and `/healthz`.

| Rule | Requirement |
|---|---|
| Body | Contains no factory name, contact or notes, in visible text, attributes (`alt`, `title`, `aria-*`), comments, or `<meta>`/Open Graph tags |
| Headers | No header value contains factory data |
| Queries | Public request handling performs **no query on `catalog_factory`** (checked by test) |
| Cards | The 001 "Name, brand" row becomes **name only**: the brand line (`card__brand`) is removed |

Updated card element table (only the changed row):

| Element | Shown when | Rule |
|---|---|---|
| Name | always | Product name only; no brand or factory line (FR-208) |

## Theme (FR-212 – FR-216)

Applies to every page rendered from `links/templates/links/base_public.html` (catalog 200, 410,
404, 429).

### Markup contract

| Element | Requirement |
|---|---|
| `<meta name="color-scheme" content="light dark">` | In `<head>` |
| Inline theme script | In `<head>`, **before** the stylesheet `<link>`; synchronous (no `defer`/`async`); reads `localStorage["catalog-theme"]`; only `"light"`/`"dark"` are applied, as `data-theme` on `<html>`; storage errors ignored |
| Stylesheet | `static/public/catalog.css` (unchanged URL scheme, whitenoise hashed name in production) |
| Toggle | In the site header: `<button type="button">` with the `hidden` attribute in the HTML, `aria-pressed`, accessible name "Modo oscuro" (visually hidden text), decorative SVG icon `aria-hidden="true"`, 44×44 px target, visible focus outline |
| `static/public/theme.js` | Loaded with `defer`; un-hides the toggle, keeps `aria-pressed` in sync ("true" = dark shown), switches `data-theme` on click and saves the choice |
| No-JS | No toggle visible (`hidden` + `[hidden]{display:none!important}`); theme follows `prefers-color-scheme` through CSS only |

### Theme resolution

| Saved choice (`localStorage`) | Device preference | Theme shown | Needs JS |
|---|---|---|---|
| none / invalid / storage blocked | light | light | no |
| none / invalid / storage blocked | dark | dark | no |
| `"light"` | any | light | yes (head script) |
| `"dark"` | any | dark | yes (head script) |
| any, JS disabled | light / dark | follows device | no |

The saved choice is applied before first paint (FR-214) and is shared by every link and later
visits on the same browser and origin. It is never sent to the server: no cookie, no query
parameter, no request (FR-216).

### Visual contract (both themes)

- Text and price elements meet WCAG 2.1 AA: ≥ 4.5:1 normal text, ≥ 3:1 large text and UI
  components (discount tag, toggle). Color values and computed ratios:
  [research.md §14](../research.md).
- Struck-through base price, larger final price, discount tag and "No disponible" tag remain
  distinguishable (strikethrough/size/weight, not color alone).
- Product photos are not filtered or inverted by the theme. Unavailable products keep the 001
  greyed image treatment in both themes.

## Unchanged, restated for clarity

- Headers on all link pages: `no-store`, `noindex, nofollow`, `no-referrer`.
- Methods other than GET/HEAD get **405** (`Allow: GET, HEAD`) from a real browser too: the
  public views are `csrf_exempt` (they never change state), so CSRF can't turn it into a 403.
  On link URLs the 405 also carries the three private headers. The admin keeps CSRF protection.
- 410/404/429 pages carry only `og:site_name` and a generic `og:title`.
- No admin assets on public pages; `theme.js` and `catalog.css` are public static files under
  `static/public/` and contain no data.
