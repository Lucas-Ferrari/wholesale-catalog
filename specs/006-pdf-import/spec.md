# Feature Specification: Import products and update prices from supplier PDFs

**Feature Branch**: `006-pdf-import` · **Created**: 2026-12-21 · **Status**: Implemented
**Input**: "There are four PDFs: two photo catalogs and two price lists. They are the files to process to load
products and update prices. Find the best way to process them and write the code. If it is not too expensive
we can call an AI model."

## User stories

### US1 (P1): Load and update products from price lists
The administrator uploads one or more supplier PDFs, reviews a preview and confirms. New codes become
products; known codes get their new price. Nothing changes before confirmation.

1. Given a list with a model in several colors, when confirmed, then there is one product per code with the
   available colors merged.
2. Given the same list again, then no product is duplicated and the preview shows no changes.
3. Given a new list with another price, then the preview shows old and new price, and confirming updates it.
4. Given the same code with different prices or size curves in two rows, then it is flagged and the
   conflicting value is not applied.

### US2 (P2): Photos
Photos come from the photo catalogs, or from the list rows when no catalog photo matches, attached by code.
The preview reports codes with no photo and catalog photos with no price.

### US3 (P2): Availability and missing products
A model whose rows are all AGOTADO is proposed for pausing. Products of the same brand and line that no list
mentions are reported and left untouched.

## Requirements

- **FR-001** Upload, preview and confirm happen in the admin (staff only).
- **FR-002** Flow is parse → stage → preview → confirm → apply (constitution VI). Parsers share one interface
  and produce one staged-row structure.
- **FR-003** Brand is `Product.brand` (form field, default "Gummi"). Line is `Product.category`, from the table
  title. Code is `Product.sku` (and the name of a new product). One product per code.
- **FR-004** Codes match across files and imports ignoring case, spaces, punctuation and a leading "ZAP"/"MH".
- **FR-005** The preview shows list price, discount and final price. The administrator chooses which becomes
  the base price; default is the list price.
- **FR-006** Rows where final ≠ list × (1 − discount), to the peso, are flagged.
- **FR-007** Unreadable rows are reported, never silently dropped.
- **FR-008** AGOTADO proposes pausing (a checkbox at confirmation, on by default). Sold-out colors are left out
  of `colors` while other colors remain.
- **FR-009** The import never deletes, restores or reactivates a product. Deleted products are only reported.
- **FR-010** Photos are added only to products that have none, at most 5, under the existing image rules.
- **FR-011** Updates change price, colors, size curve and an empty category; never the name.
- **FR-012** If the catalog changed between preview and confirmation, the preview is shown again.

## Out of scope

AI extraction (see research.md), scanned PDFs, matching a photo to a specific color, stock quantities.

## Success criteria

Every table row of the four current files is staged; every price matches the page; a re-import creates nothing.
