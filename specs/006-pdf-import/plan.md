# Implementation Plan: supplier PDF import

## Summary

A new Django app `importer` parses uploaded PDFs, stages the rows in one table, shows a preview in the admin
and applies it on confirmation. No AI, no background worker, no new service (research.md).

## Constitution check

| Principle | How it is met |
|---|---|
| I Simple monolith | Same process; parsing runs in the request (seconds, see research.md §5) |
| II Money is exact | `Decimal` from the page text; staged as decimal strings; cross-check calls `catalog.pricing.final_price` |
| III Admin first | `ModelAdmin` with a custom preview view. Custom because the admin's forms cannot express "upload, review a computed diff, confirm" |
| IV Public links | No public route. Staged photos are served only through a staff admin view |
| V Tests | Synthetic PDFs generated in tests; no supplier data |
| VI Human-confirmed imports | Parsing writes only staging; `apply` is the only writer of products |
| Dependencies | pdfplumber, pypdfium2 (runtime), reportlab (dev): research.md §4 |
| 512 MB | Pages are processed one at a time and released; peak memory measured in research.md §5 |

No violations, no Complexity Tracking entries.

## Design

```text
importer/
  staging.py        StagedRow: the one structure every parser returns
  parsers/          base.py (Parser protocol, parse_pdf), price_list.py, photo_catalog.py
  pdfimages.py      placed images of a page, with transparency and orientation
  codes.py          match key for codes; which list code an odd photo code means
  planning.py       staged rows + current catalog -> plan (read only)
  service.py        stage(uploads), apply(batch), discard(batch)
  models.py         ImportBatch (rows and warnings as JSON, status)
  admin.py          upload form, preview, confirm, staged photo view
```

- **Staging storage**: one `ImportBatch` row holds the parsed rows as JSON. The rows are a disposable snapshot
  of the supplier's file, never queried field by field. Amounts are decimal strings; the currency is the
  batch's (`ARS`). Photos are written under `MEDIA_ROOT/imports/<batch>/` and removed on apply or discard.
  The PDFs themselves are not kept.
- **Photo code choices** made in the preview are stored in `ImportBatch.assignments` and are part of the plan
  fingerprint.
- **Planning** is recomputed for the preview and again at confirmation; a fingerprint of the plan detects a
  catalog that changed in between (FR-012).
- **Guardrails**: `importer` joins the money and stored-price architecture tests and the import-linter roots.

## Risks

- A new supplier layout: the parser reports unrecognized files and unreadable rows instead of guessing.
- A large upload runs inside one request: fine for these files; revisit if it approaches the proxy timeout.
