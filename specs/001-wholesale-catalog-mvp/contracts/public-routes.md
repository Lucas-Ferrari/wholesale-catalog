# Contract: Public HTTP Routes

Everything an unauthenticated visitor can reach. All public routes are `GET`/`HEAD` only; any
other method returns **405** (constitution IV, FR-014). Entities and states: [data-model.md](../data-model.md).

## Common headers on link pages (all states)

| Header | Value |
|---|---|
| `Cache-Control` | `no-store` |
| `X-Robots-Tag` | `noindex, nofollow` |
| `Referrer-Policy` | `no-referrer` |
| `Content-Type` | `text/html; charset=utf-8` |

Every link page also includes `<meta name="robots" content="noindex">` and loads no admin assets.

## `GET /c/<name>-<code>/` and `GET /c/<code>/`

Route pattern: optional name part `[a-z0-9-]+` followed by `-`, then the 8-character code from
the alphabet `abcdefghjkmnpqrstuvwxyz23456789`. A trailing slash is canonical; a missing slash
redirects (Django `APPEND_SLASH`).

| Situation | Status | Body |
|---|---|---|
| Code exists, name part equals the current `name_slug`, link active | **200** | Catalog page (below) |
| Code exists, name part missing, outdated or altered | **301** → canonical `public_path` | — |
| Code exists, link deactivated | **410** | "Este link ya no está disponible" page |
| Code exists, link expired | **410** | Same page as deactivated (no distinction shown to the client) |
| Code doesn't exist (or isn't 8 valid characters) | **404** | "Link no encontrado" page |
| Unknown code, and more than 20 failed lookups from this IP in the last 10 minutes | **429** | Short "demasiados intentos" page; `Retry-After` header |

Order of checks: code lookup → if the code exists: redirect if not canonical → state check →
render (200/301/410), with **no rate-limit check at all**. If the code doesn't exist: if this IP
is over the limit → 429, otherwise record the failure → 404. Existing codes are never blocked, so
clients sharing a public IP (mobile carrier NAT, office Wi-Fi) are never locked out of their own
link by someone else's failed guesses. A redirect to a deactivated/expired link is allowed: the
canonical URL then answers 410.

**Counting**: only 404 outcomes increment the IP's failed-lookup counter. 200, 301 and 410 never do.

### 200: catalog page content

- Header: site name/logo (`SITE_NAME`), "Catálogo para {client_label}".
- One card per `LinkItem`, in public order (available by `position`, then unavailable by `position`).
- Each card:

| Element | Shown when | Rule |
|---|---|---|
| Cover image (480 px WebP, lazy-loaded, fixed `width`/`height`) | product has ≥ 1 image | No placeholder box when there are no images (spec edge case) |
| Name, brand | always | |
| SKU, size curve, min. quantity, colors, category, description | field not blank | Omitted entirely when blank; no empty labels |
| Base price, struck through | `discount_pct > 0` | `<s>` element, smaller text |
| Final price, larger | `discount_pct > 0` | `final_price`, visually more prominent (FR-011) |
| Base price, normal | `discount_pct == 0` | No strikethrough (spec US3 scenario 3) |
| "No disponible" label | product `paused` or `deleted` | Card visually muted; prices still shown |
| Discount badge (e.g. "-15%") | `discount_pct > 0` | Formatted with up to 2 decimals, no trailing zeros (`-12.5%`) |

- Prices formatted by the `ars` filter: `$ 48.237,51`.
- All products unavailable → every card shows "No disponible"; the page still renders (200).
- Readable with JavaScript disabled; no JavaScript in the MVP.

### 200: Open Graph tags (WhatsApp preview)

| Tag | Value |
|---|---|
| `og:title` | `Catálogo para {client_label}` |
| `og:description` | `{n} productos` (n = number of items in the link) |
| `og:image` | Absolute URL (`SITE_URL` + path) of the 1200 px rendition of the first **available** item's cover; omitted if none has an image |
| `og:type` | `website` |
| `og:site_name` | `SITE_NAME` |

410, 404 and 429 pages carry only `og:site_name` and a generic `og:title` (`SITE_NAME`). They
never include the client's name, products or prices.

## `GET /media/r/<filename>`

Serves image renditions only.

| Situation | Status | Headers |
|---|---|---|
| `<filename>` matches `^[a-f0-9]{16,64}-(480\|1200)\.webp$` and the file exists in the renditions directory | **200** | `Content-Type: image/webp`, `Cache-Control: public, max-age=31536000, immutable` |
| Anything else (other names, path traversal, originals) | **404** | — |

Originals under `media/originals/` have no public route at all (FR-003a).

## `GET /healthz`

| Situation | Status | Body |
|---|---|---|
| App up and DB reachable | **200** | `ok` |
| DB query fails | **503** | `error` |

Used by the Railway health check. Exposes no version or configuration details.

## `GET /static/...`

Static files (client CSS, admin assets) served by whitenoise with hashed filenames and long cache
headers. Contains no data.

## Everything else

- `/admin/...` requires an authenticated staff session (see [admin.md](admin.md)); anonymous
  visitors are redirected to the admin login page.
- Any other path → **404** with the generic "not found" page (no admin links, no link listing).
