# Research: importing the supplier's PDFs

**Date**: 2026-12-21. Inputs: the four supplier PDFs (two photo catalogs, two price lists). They are not in
the repository; only aggregate figures appear here.

## 1. What the files are

| File kind | Files | Pages | How they were made | Text layer |
|---|---|---|---|---|
| Price list | 2 | 3 + 7 (tall pages) | Excel export | Real ruled tables: FOTO, CODIGO, COLOR, CURVA, ENTREGA, PRECIO, DTO, PRECIO FINAL; one photo per row; section titles as merged rows |
| Photo catalog | 2 | 55 + 53 | Canva | Real text: the model code (large type) and color captions. The shoes are separate embedded images with transparency |

The first expectation was that the photo catalogs were "mostly images" needing OCR or a vision model. That is
only half true: the pictures are images, but every code and caption is selectable text.

Quirks found in the real files, all handled by the parser:

- Cell text wraps mid-word ("…/DO" + "RADO", a single trailing letter on its own line).
- A stray space inside some amounts ("$1 2.345").
- Empty DTO means no discount. Size curve cells carry a second and third line (pairs per box).
- Canva pages contain shadows, logos and full-page lifestyle photos next to the product cut-outs; some images
  are nested in flipped groups.
- The same model is written differently in a catalog and in a list (spaces, hyphens, with or without the
  "ZAP"/"MH" prefix).

## 2. Approaches compared

| Approach | Accuracy on these files | Cost per run (all four) | Notes |
|---|---|---|---|
| **Deterministic** (text tables + embedded images) | Measured, see §5 | USD 0 | Exact digits; repeatable; no network; supplier files stay on the server |
| Vision model reads page images | **Not measured** (no API key available) | Estimated, see below | Digits can be misread silently; tall list pages must be tiled or they are downscaled; photos would still need the deterministic extraction |
| Hybrid (deterministic + model for leftovers) | Not measured | Below the vision figure | Nothing is left over that a model is needed for: codes, prices and photos are all in the file |

### Estimated AI cost (not measured)

Basis: 108 catalog pages plus the 10 tall list pages cut into 40 tiles = 148 images; about 1,600 input tokens
per image (Claude charges one token per 28×28 px patch) plus about 500 tokens of instructions per request,
and about 27k output tokens: roughly 310k input and 27k output tokens per run. Gemini's figure uses its
documented 1,120 tokens per image at high resolution and excludes thinking tokens.

| Model (list price per million tokens, input / output) | About per run |
|---|---|
| Claude Sonnet 5.6 (USD 2 / 10) | USD 0.90 |
| Claude Haiku 5.5 (USD 0.10 / 0.50) | USD 0.05 |
| Gemini 3.8 Flash (USD 1.50 / 7.50 from 2027-01-01; half that until then) | USD 0.55 |
| Gemini 3.5 Flash-Lite (USD 0.30 / 2.50) | USD 0.15 |

Cost is not the obstacle. Accuracy and verification are: a model's misread price looks exactly like a right one.

### Subscriptions are not API keys

- Claude: paid plans and the Claude Console (API keys) are separate products, billed separately
  ([help center](https://support.claude.com/en/articles/9876003-i-have-a-paid-claude-subscription-pro-max-team-or-enterprise-plans-why-do-i-have-to-pay-separately-to-use-the-claude-api-and-console)).
- Gemini: the API is billed through a Google Cloud project. On unpaid quota Google may use submitted content to
  improve its products and human reviewers may read it
  ([terms](https://ai.google.dev/gemini-api/terms), effective 2026-03-23), which matters for supplier price lists.
- Prices: [Claude](https://platform.claude.com/docs/en/about-claude/pricing),
  [Gemini](https://ai.google.dev/gemini-api/docs/pricing), read on 2026-12-21.

## 3. Decision

**Deterministic extraction only. No AI call, no API key, no new environment variable.** Every value the
import needs is in the files as text or as an embedded image. The administrator's preview (constitution VI) is
the safety net, and the parser interface leaves room for a model-backed parser if a future supplier sends
scanned pages.

Revisit if: a file arrives with no text layer (the import already refuses it with a message), or the supplier
changes layout often enough that maintaining the parser costs more than about a dollar per run.

## 4. Libraries

| Package | License | Why |
|---|---|---|
| pdfplumber 0.11 (pdfminer.six) | MIT | Finds the ruled tables and positioned words |
| pypdfium2 5 (PDFium) | Apache-2.0 or BSD-3-Clause | Decodes embedded images with their transparency and placement |
| reportlab 5 (dev only) | BSD | Builds synthetic PDFs for tests |

Rejected: PyMuPDF (AGPL or commercial license); Camelot/Tabula (extra system or Java dependencies);
poppler command line tools (system packages in the image).

## 5. Measurements on the real files


Measured on 2026-12-21 on a throwaway database (Apple Silicon laptop, macOS), with the four files uploaded
together.

| File | Read | Cross-check |
|---|---|---|
| Price list A (3 pages) | 92 rows of 92 | Independent count of delivery cells in the page text; 92 rows with a photo; 2 AGOTADO rows |
| Price list B (7 pages) | 154 rows of 154 | Same method; 154 rows with a photo; 5 AGOTADO rows |
| Photo catalog A (55 pages) | 50 model pages of 50 | The other 5 pages are covers and dividers; every model page yields photos |
| Photo catalog B (53 pages) | 45 model pages of 45 | The other 8 pages are covers and dividers; every model page yields photos |

- **Prices**: no row is unreadable, and every row's discounted amount equals list × (1 − discount). A random sample of
  40 rows was compared by eye with page renders (code, color, curve, availability, list, discount, discounted amount):
  40 of 40 match.
- **Result**: 101 products in 5 lines, 1 proposed for pausing, 237 photos, no product without a photo. 77
  products take their photos from the catalogs, the rest from the list rows.
- **Discounts**: 1 code has a color with a different discount. That is legitimate; the preview shows each
  color's discount.
- **Codes written differently**: 2 catalog codes differ from the list by an extra suffix or a repeated digit.
  Both are assigned automatically to the right product (checked by comparing the photos); none stays unmatched.
- **Re-import** of the same four files: 0 new, 0 updates, 101 unchanged.
- **Time**: about 6 s to upload and preview, 6 s to confirm. **Peak memory**: about 200 MB for one process
  running parse and apply. Not measured inside the 512 MB container or on the production host.
- **Visual check of photos**: contact sheets of all catalog pages were reviewed after adding the filters for
  shadows, logos, badges and lifestyle photos. Photos are matched by code, not by color, so a product can show
  a color that the list marks as sold out.
