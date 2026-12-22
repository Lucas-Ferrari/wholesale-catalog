# Feature Specification: Integrate factories and dark mode (002) with 004, 005 and 006

**Feature Branch**: `Lucas-Ferrari/007-integrate-factories` · **Created**: 2026-12-21 · **Status**: Implemented

Production runs 002 with its migrations applied. 004, 005 and 006 were built without it. This merges them,
so the result can be deployed over the production database.

## Decisions (they override specs 002-006)

- The factory (002) is the brand. There is no `Product.brand`. Where 004-006 say "marca", read the factory
  (its name). "Línea" stays `Product.category`.
- **The brand is shown to clients** (reverses 002 FR-208 for the name only): group cards, headings, product
  cards and the detail popover. Contact, notes and any other factory field never reach a public page.
- The base price is the list price. No user-visible string says "final".
- Product codes follow the price list; a different discount on one color is legitimate.

## Requirements

- **FR-701**: The upgrade from 002 MUST only add migrations; catalog 0001-0005 and links 0001 are unchanged.
- **FR-702**: The importer matches the factory by name ignoring case, and creates it only on confirmation.
- **FR-703**: Codes match existing products of that factory by SKU, or by name when a product has no SKU
  (which then receives the code).
- **FR-704**: A new code is not created, and is reported, when a live product of another factory has it, or a
  product of this factory without SKU has it inside its name.
- **FR-705**: Colors and size curves that differ only in case or separators are not changes.
- **FR-706**: A photo tagged with a color keeps its tag when the color leaves the product (an import drops
  sold-out colors) and does not block later edits.
- **FR-707**: Everything else in 002 keeps working, including 405 with private headers on public routes and
  hidden prices for unavailable products.

## Plan notes

- `importer` 0003 renames `ImportBatch.brand` to `factory_name` (the importer was never deployed).
- "Crear link para cliente" moved from `catalog.admin` to `links.admin` (`catalog` must not import `links`).
- The inline template that reloads the page on pagination (004) is now used by the factory page too.
- No new dependencies. Constitution check: no violations.

## Before deploying

- Verify a database backup (constitution, Development Workflow); see 002 quickstart § Deploy.
- Factory names are now public: check none holds a phone number or a private note.
