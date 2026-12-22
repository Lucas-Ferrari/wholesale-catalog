# Feature Specification: Grouped Client Catalog Page

**Feature Branch**: `Lucas-Ferrari/005-grouped-client-view`
**Created**: 2026-12-21
**Status**: Implemented
**Input** (owner, Spanish): "Cuando el cliente entra al catálogo, si tiene varias líneas agregadas quiero
que primero aparezca una vista con una tarjeta por línea/marca; el cliente hace clic en una y se abren
todos los productos de esa marca que le agregamos. Si no tiene varias, que se muestre directamente. Y si
abre todos, que estén agrupados por marca: un titularcito y debajo todos los productos de esa marca."

## Definitions

- **Marca** is `Product.brand`. **Línea** is the existing `Product.category` field.
- A **group** is the pair (marca, línea) over the products of one client link. Its title is
  `Marca · Línea`, or just the marca when the línea is empty. All current supplier data is one brand with
  several lines, so grouping by brand alone is not enough.

## User Story (P1)

As a wholesale client with a long offer, I want to pick a line first so that I can find what I came for
without scrolling through every product.

**Acceptance Scenarios**

1. **Given** an active link whose products form two or more groups, **When** the client opens the link
   URL, **Then** they see one card per group (title, product count, cover image from that group) and a
   "Ver todo" option, and no product prices.
2. **Given** that screen, **When** they tap a group card, **Then** only that group's products are shown,
   with a way back.
3. **Given** that screen, **When** they tap "Ver todo", **Then** every product is shown, under one heading
   per group.
4. **Given** a link whose products form exactly one group, **When** they open it, **Then** the products
   are shown directly, with no card screen and no back link.
5. **Given** a URL naming a group that is not in the link, **When** they open it, **Then** they get the
   card screen (or the products, if there is only one group), never an error.

## Requirements

- **FR-501**: Group view and "Ver todo" MUST be plain links to server-rendered pages: usable without
  JavaScript, mobile first, Spanish (es-AR).
- **FR-502**: Within a group, available products come first, then unavailable ones, each by admin position
  (spec 001 FR-012). With several groups this ordering applies per group, not across the whole page.
- **FR-503**: Groups are listed by marca then línea, ignoring case and accents, so one marca's lines stay
  together. Groups with no available product go last and are labeled "No disponible".
- **FR-504**: The product count on a card and in "Ver todo" includes unavailable products.
- **FR-505**: The cover of a group card is the first image among its products in display order, so an
  available product's photo is preferred. With no image, show the initial used by product cards.
- **FR-506**: Public rules are unchanged: GET/HEAD only, `no-store` / `noindex` / `no-referrer`, prices
  only from `catalog.pricing.final_price`, rate limiting, 404 / 410 / 429 behaviour, WhatsApp preview
  tags (describing the whole link).
- **FR-507**: The canonical 301 redirect MUST keep the query string.
- **FR-508**: Links with 400+ products MUST render with a number of database queries that does not grow
  with the number of products, and the HTML MUST be compressed for clients that accept it.

## Assumptions

- Values are compared after trimming surrounding spaces; otherwise marca and línea are taken as stored
  (`Sur` and `SUR` are two groups).
- Group order is alphabetical (FR-503). The request did not say; admin position orders products, not groups.
- A link with no products keeps today's page.
- Product cards keep their current fields, including "Categoría".

## Out of scope

Model changes, migrations, admin changes, importer, search, filters, pagination.
