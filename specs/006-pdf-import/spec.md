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
4. Given the same code with different list prices or size curves in two rows, then it is flagged and the
   conflicting value is not applied.
5. Given colors of one code with different discounts (e.g. a clearance color), then nothing is flagged and the
   preview shows each color's discount.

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
- **FR-004a** The list's spelling of a code is canonical. A photo catalog code that matches no code is assigned
  automatically only when exactly one list code fits it, that code has no catalog page of its own and no other
  photo code claims it. "Fits" means either (a) the list code, ending in a digit, plus up to three letters, when
  no list code is that code plus other letters; or (b) the list code with one digit repeated, giving a number
  longer than any in that code's family. Numbers that merely differ never match.
- **FR-004b** The preview shows every such photo code with its assignment. The administrator can change it,
  remove it or assign an unmatched code by hand. A choice not yet shown in a preview is never applied: the
  preview is shown again first.
- **FR-005** The base price is the list price (column PRECIO). The preview shows it with the discount of each
  color. The supplier's discounted amount is not shown, and importer screens never use the word "final".
  What each client pays is decided outside the importer.
- **FR-006** Rows whose discounted amount ≠ list × (1 − discount), to the peso, are flagged.
- **FR-007** Unreadable rows are reported, never silently dropped.
- **FR-008** AGOTADO proposes pausing (a checkbox at confirmation, on by default). Sold-out colors are left out
  of `colors` while other colors remain.
- **FR-009** The import never deletes, restores or reactivates a product. Deleted products are only reported.
- **FR-010** Photos are added only to products that have none, at most 5, under the existing image rules.
- **FR-011** Updates change price, colors, size curve and an empty category; never the name.
- **FR-012** If the catalog changed between preview and confirmation, the preview is shown again.

## Out of scope

AI extraction (see research.md), scanned PDFs, matching a photo to a specific color, stock quantities,
per-color discounts in the catalog or in client links (to be decided with the user).

## Success criteria

Every table row of the four current files is staged; every price matches the page; a re-import creates nothing.
