# Implementation Plan: Build Client Links by Brand or Line

**Branch**: `004-bulk-add-by-brand` | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

## Summary

Three extra (non-model) fields on the client link admin form select brands, lines and one discount. After
the rows are saved, the missing active products are bulk-created. The products inline is paginated with
Unfold's `per_page`. No model changes, migrations, settings changes or new dependencies.

## Constitution Check

| Principle | Status |
|---|---|
| I. Simple monolith | ✅ Same process and database. One 3-line inline script, no build step. |
| II. Money is exact | ✅ `DecimalField`; no price stored; `final_price` unchanged. |
| III. Admin for operators | ✅ Plain `ModelAdmin` form fields and inline. No custom view. |
| IV. Secure public links | ✅ Admin only. |
| V. Tested business rules | ✅ Integration tests in `tests/integration/test_link_bulk_add.py`. |
| VI. Human-confirmed imports | n/a: links existing catalog products; no catalog data is written. |

## Design

- **Selection** (`links/admin.py`): `ClientLinkForm` adds `add_brands`, `add_categories`
  (checkboxes with active-product counts) and `add_discount_pct`. `clean()` resolves the matching active
  products onto the instance, so the inline formset can count them for "at least one product".
- **Adding** (`save_related`): after the inline is saved, `bulk_create` the matching products not yet in
  the link, positioned after the last row. The admin view is already one transaction.
- **Large links**: before this change a 450-row form posts about 2,700 fields, over
  `DATA_UPLOAD_MAX_NUMBER_FIELDS` (1,000), and renders one autocomplete query per row.
  `per_page = 50` keeps a save near 300 fields. Raising the limit was rejected: it leaves the slow page
  and Django's formset cap of 2,000 rows.
- **Page switching**: Unfold 0.112 switches inline pages with htmx, replacing the table but not the
  management form, so `INITIAL_FORMS` goes stale (a shorter last page fails to save). The inline template
  `admin/links/linkitem_inline.html` turns those clicks into normal page loads.
