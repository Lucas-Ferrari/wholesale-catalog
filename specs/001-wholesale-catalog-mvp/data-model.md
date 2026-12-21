# Data Model: Wholesale Catalog MVP

Phase 1 output for [plan.md](plan.md). Field types are Django model fields. Requirement ids refer
to [spec.md](spec.md).

```text
User (django.contrib.auth) ── admins only, created via CLI

Product 1 ──── * ProductImage
   │
   └── 1 ──── * LinkItem * ──── 1 ClientLink
```

## Administrator → `django.contrib.auth.models.User`

No custom model. Both admins are `is_staff=True, is_superuser=True`, created with
`createsuperuser` (FR-001, research §14). No public sign-up exists.

## Product (`catalog.Product`)

| Field | Type | Required | Rules |
|---|---|---|---|
| `id` | BigAutoField | auto | Internal only, never in public URLs |
| `name` | CharField(200) | ✅ | Name/model |
| `brand` | CharField(120) | ✅ | Brand/factory |
| `base_price` | DecimalField(12, 2) | ✅ | `> 0`. Authoritative selling price (FR-003, FR-008) |
| `currency` | CharField(3) | ✅ | ISO 4217, default `"ARS"`; choices limited to `ARS` for the MVP |
| `status` | CharField(10), choices | ✅ | `active` / `paused` / `deleted`, default `active` (FR-002) |
| `sku` | CharField(60) | — | Blank allowed. Not unique (different factories may reuse codes) |
| `size_curve` | CharField(120) | — | Free text, e.g. `35-40` or `35/36/37/38/39/40` |
| `min_bundle_qty` | PositiveIntegerField | — | Null allowed. Minimum units/curves per order |
| `colors` | CharField(200) | — | Free text, comma-separated |
| `category` | CharField(80) | — | Free text (no category table in the MVP) |
| `description` | TextField | — | Blank allowed |
| `created_at` | DateTimeField(auto_now_add) | auto | UTC |
| `updated_at` | DateTimeField(auto_now) | auto | UTC |

**Indexes**: `status`; (`brand`, `name`) for admin search and ordering.

**Default admin queryset** excludes `status="deleted"`; the "Deleted" filter shows only deleted
products.

### Product status lifecycle (FR-002)

```text
           pause                    delete
 active ─────────► paused ─────────────────► deleted
   ▲                │  ▲                       │
   └── reactivate ──┘  └────── restore ────────┘
   └──────────────── delete ──────────────────►
```

| Transition | Allowed | Effect on client links |
|---|---|---|
| active → paused | ✅ | Product shows "No disponible", sorted last |
| paused → active | ✅ | Product shows as available again with current price |
| active/paused → deleted | ✅ | Product shows "No disponible", sorted last; hidden from admin catalog and link picker |
| deleted → paused | ✅ (restore) | Still "No disponible" until reactivated (restore never makes it available by itself) |
| deleted → active | ❌ directly | Must restore (→ paused) then reactivate |
| any → physically removed | ❌ never | Admin "delete" action is replaced by the soft-delete action |

**Derived**: `is_available = (status == "active")`.

## ProductImage (`catalog.ProductImage`)

| Field | Type | Required | Rules |
|---|---|---|---|
| `product` | ForeignKey(Product, CASCADE, related_name=`images`) | ✅ | |
| `original` | ImageField(upload_to=`originals/`) | ✅ | ≤ 5 MB; JPEG/PNG/WebP/HEIC detected from content (FR-003a) |
| `rendition_480` | CharField(255) | auto | Relative path of the 480 px WebP, set on save |
| `rendition_1200` | CharField(255) | auto | Relative path of the 1200 px WebP, set on save |
| `position` | PositiveSmallIntegerField | ✅ | Order within the product; lowest = cover |
| `created_at` | DateTimeField(auto_now_add) | auto | |

**Rules**:
- At most **5** images per product (inline `max_num=5` plus model `clean()` check).
- Ordering: `position`, then `id`. The first one is the cover.
- Renditions are regenerated when `original` changes. When an image is removed, its original
  and rendition files are deleted from disk.
- An invalid image rejects only the image with a field error; the rest of the product form keeps
  what the admin typed (spec edge case "Invalid image upload").

## ClientLink (`links.ClientLink`)

| Field | Type | Required | Rules |
|---|---|---|---|
| `id` | BigAutoField | auto | Internal only |
| `client_label` | CharField(120) | ✅ | Client name shown on the page and used for the URL name part |
| `code` | CharField(8), unique | auto | Generated at creation, immutable, alphabet `abcdefghjkmnpqrstuvwxyz23456789` (FR-005) |
| `is_active` | BooleanField | ✅ | Default `True`. Manual deactivate/reactivate (FR-009) |
| `expires_on` | DateField | — | Null = never expires. Valid through 23:59:59 Argentina time that day (FR-004) |
| `created_at` | DateTimeField(auto_now_add) | auto | |
| `updated_at` | DateTimeField(auto_now) | auto | |

**Derived** (never stored):
- `name_slug` = `slugify(client_label)` truncated to 50 characters at a hyphen boundary.
- `public_path` = `/c/{name_slug}-{code}/`, or `/c/{code}/` when `name_slug` is empty.
- `state`, evaluated in this order:
  1. `deactivated` if `is_active` is false
  2. `expired` if `expires_on` is set and `timezone.localdate() > expires_on`
  3. `active` otherwise

### ClientLink state (FR-009, FR-013)

```text
          deactivate                     (date passes)
 active ─────────────► deactivated     active ───────────► expired
   ▲                       │              ▲                   │
   └────── reactivate ─────┘              └── edit expires_on ┘
                                              to today/later or clear it
```

A link that is both deactivated and past its date shows as `deactivated` in the admin; the
public result is the same (410).

## LinkItem (`links.LinkItem`)

| Field | Type | Required | Rules |
|---|---|---|---|
| `link` | ForeignKey(ClientLink, CASCADE, related_name=`items`) | ✅ | |
| `product` | ForeignKey(Product, PROTECT) | ✅ | PROTECT: products are never physically deleted anyway |
| `discount_pct` | DecimalField(5, 2) | ✅ | Default `0`. Validators: `0 ≤ x ≤ 60`; max 2 decimals (FR-006, FR-007) |
| `position` | PositiveSmallIntegerField | ✅ | Admin-defined order (research §13) |

**Constraints**:
- Unique (`link`, `product`): a product appears at most once per link.
- DB check constraint `discount_pct BETWEEN 0 AND 60` as a second line of defense behind form
  validation.
- The link product picker offers only `active` and `paused` products (deleted are excluded);
  existing items pointing to products deleted later remain.

**Derived** (computed per request, never stored, constitution II):
- `final_price = pricing.final_price(product.base_price, discount_pct)`
- `has_discount = discount_pct > 0`
- `is_available = product.status == "active"`

**Public ordering** (FR-012): available items by `position`, then unavailable items by `position`.

## Validation summary

| Rule | Where it's enforced | Source |
|---|---|---|
| Discount 0–60, ≤ 2 decimals | Form field + model validators + DB check constraint | FR-007, FR-006 |
| Base price > 0, 2 decimals | Model validator + DecimalField | FR-003 |
| ≤ 5 images, ≤ 5 MB, allowed formats | Inline `max_num` + model `clean()` + image validator | FR-003a |
| Unique product per link | DB unique constraint + inline formset error | data integrity |
| Code unique, immutable | DB unique constraint; field not editable in admin | FR-005 |
| No physical product deletion | Admin delete action and permission removed; soft-delete action instead | FR-002 |
