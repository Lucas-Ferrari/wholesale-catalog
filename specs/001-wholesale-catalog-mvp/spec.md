# Feature Specification: Wholesale Product Catalog & Custom Client Links (MVP)

**Feature Branch**: `001-wholesale-catalog-mvp`
**Created**: 2026-12-16
**Status**: Ready for Planning
**Input**: User description: "MVP for a wholesale footwear and multi-product sales catalog managed by two administrators, supporting manual product management, dynamic custom client links with product selection, percentage-based per-product discounts (up to 60%), expiration/manual deactivation, and public read-only catalog viewing without client authentication."

## Clarifications

### Session 2026-12-16

- Q: How precise should discounts be, and how should the final discounted price be rounded? → A: Discounts allow up to 2 decimal places (e.g., `12.5%`, `12.75%`); final price is kept to the centavo (2 decimal places), rounded half up.
- Q: When an admin sets an expiry on a link, what exactly is the moment the link stops working? → A: The admin picks a calendar date (no time); the link remains accessible through 23:59:59 of that date in `America/Argentina/Buenos_Aires` time and is blocked from 00:00:00 of the following day.
- Q: What's the difference between pausing a product and deleting it, from the admin's side? → A: Paused products stay in the admin catalog, can be reactivated, and can be added to links (shown as "No disponible" until reactivated). Deleted products are hidden from the admin catalog and from link product selection, and can be restored from a "Deleted" filter. Neither state is ever physically removed.
- Q: How many images can a product have, and how big can each uploaded file be? → A: Up to 5 images per product, max 5 MB each; accepted formats JPEG, PNG, WebP, HEIC. The first image is the cover. The system generates optimized versions for the public view; originals are never served to clients.
- Q: Should a client link's URL include the client's name next to the random code, or only the code? → A: Client name + code (e.g., `/c/zapateria-lopez-k7m2x9pq`). The name part is derived from the client label and is decorative only; the link is resolved by the 8-character code alone, and renaming the client redirects old URLs to the current one.

## User Scenarios & Testing

### User Story 1 - Manage Base Product Catalog (Priority: P1)

As an Administrator (sales representative or co-administrator), I want to authenticate with a username and password and manage a centralized catalog of products from different factories and brands, so that all base product information and current selling prices are stored in one place.

**Why this priority**: The base product catalog is the foundational data source required before any custom client selection or shareable link can be created.

**Independent Test**: An administrator logs in, creates a product with required and optional fields, edits its base price, pauses/deletes the product, and verifies the changes persist in the admin catalog.

**Acceptance Scenarios**:

1. **Given** an unauthenticated user navigates to the admin area, **When** they enter valid administrator credentials (username and password), **Then** the system grants access to the administration panel.
2. **Given** an unauthenticated user navigates to the admin area, **When** they enter invalid credentials, **Then** the system denies access and displays an authentication error message.
3. **Given** an authenticated administrator, **When** they create a new product providing at least its name/model, brand/factory, base selling price, and currency (defaulting to ARS), with optional SKU, size curve, minimum bundle/curve quantity, colors, category, description, and up to 5 images, **Then** the product is saved as active in the base catalog.
4. **Given** an authenticated administrator, **When** they update the base selling price of an existing product, **Then** the new base price is saved and immediately becomes the authoritative price for all calculations referencing that product.
5. **Given** an authenticated administrator, **When** they pause or delete a product from the base catalog, **Then** the product is marked as paused or deleted (never physically removed) and remains in existing client links that reference it, shown as "No disponible".
6. **Given** an authenticated administrator and a paused product, **When** they reactivate it, **Then** it becomes active again and appears as available in every client link that includes it.
7. **Given** an authenticated administrator and a deleted product, **When** they open the "Deleted" filter and restore it, **Then** it returns to the admin catalog with `paused` status and can be selected for links again.

### User Story 2 - Create and Manage Custom Client Links with Discounts (Priority: P2)

As an Administrator, I want to create custom shareable links containing a selected subset of products, optionally apply a percentage discount per product (up to 60%), set an optional expiration date, and manage/deactivate links from an admin panel, so that I can tailor commercial offers for each wholesale client.

**Why this priority**: Generating tailored, shareable links with per-product discounts is the core commercial workflow that replaces sending static PDFs/spreadsheets manually.

**Independent Test**: An administrator creates a new client link selecting multiple products, applies a valid percentage discount (e.g., 15%) to one product, optionally sets an expiration date, saves the link, verifies the generated URL is unique, and subsequently deactivates the link from the admin panel.

**Acceptance Scenarios**:

1. **Given** an authenticated administrator, **When** they create a custom client link with a client label/name and select one or more products from the base catalog, **Then** the system generates a unique public shareable URL made of the client name and an 8-character code (e.g., `/c/zapateria-lopez-k7m2x9pq`).
2. **Given** an administrator is configuring products inside a custom client link, **When** they assign a percentage discount between `0%` and `60%` inclusive to an individual product, **Then** the system calculates and stores the discount percentage for that product within that specific link.
3. **Given** an administrator is configuring a product discount inside a custom client link, **When** they enter a discount percentage greater than `60%` or less than `0%`, **Then** the system rejects the value and displays a validation error stating the discount MUST be between `0%` and `60%`.
4. **Given** an administrator is creating or editing a custom client link, **When** they specify an expiration date, **Then** the link remains accessible through 23:59:59 of that date (Argentina time, `America/Argentina/Buenos_Aires`) and becomes inaccessible from 00:00:00 of the following day.
5. **Given** an authenticated administrator viewing the link management panel, **When** they manually deactivate an active link, **Then** the link status changes to inactive and public access to that link is immediately blocked.
6. **Given** a product's base selling price is updated in the base catalog, **When** a custom client link referencing that product is later viewed, **Then** the link MUST reflect the updated base price and dynamically recalculate the discounted price using the link's stored discount percentage.

### User Story 3 - View Public Custom Client Catalog (Priority: P3)

As a Wholesale Client, I want to open a shared link directly without creating an account or logging in and easily browse the selected products and their pricing (including strikethrough base prices and larger discounted prices when applicable), so that I can quickly review the offer from my device.

**Why this priority**: Client adoption depends on frictionless, read-only access to the tailored offer directly from the shared link.

**Independent Test**: An unauthenticated user opens an active client link and verifies all selected products display correctly, discounted items show strikethrough base price plus a more prominent discounted price, unavailable products appear at the bottom with an unavailable label, and expired/deactivated links cannot be viewed.

**Acceptance Scenarios**:

1. **Given** an active, non-expired custom client link, **When** a client opens the URL without logging in, **Then** the system displays the curated product selection in a clean, read-only view.
2. **Given** a product inside a client link has a discount greater than `0%`, **When** the client views the product, **Then** the system displays the current base price with strikethrough formatting and the recalculated final discounted price rendered visually larger/more prominently.
3. **Given** a product inside a client link has a `0%` discount (or no discount), **When** the client views the product, **Then** the system displays only the current base selling price without strikethrough formatting.
4. **Given** a product included in a client link has been paused or deleted from the base catalog, **When** the client opens the link, **Then** the product MUST still be displayed, labeled as unavailable ("No disponible"), and sorted to the end of the product list.
5. **Given** all products in a client link have been paused or deleted from the base catalog, **When** the client opens the link, **Then** all products are displayed with the unavailable ("No disponible") label.
6. **Given** a client opens a link that has been manually deactivated by an administrator or has passed its expiration date, **When** the page loads, **Then** the system MUST NOT display the product catalog and instead displays a clear message indicating the link is no longer active/available.

## Edge Cases & Failure Modes

- **Deleted or paused product referenced by active links**: The product MUST remain visible within any custom client link that already includes it, MUST display an explicit "No disponible" (unavailable) label, and MUST be positioned after all active/available products at the end of the list.
- **No active products remaining in a link**: If every product associated with an active link is paused or deleted, the link remains viewable and displays all associated products marked as "No disponible".
- **Discount boundary validation**: Discounts MUST be strictly validated within `[0%, 60%]`. Any attempt to set a discount `< 0%` or `> 60%` MUST be rejected with a clear validation error and MUST NOT be saved.
- **Live price propagation**: When a product's base selling price changes in the base catalog, every existing client link referencing that product MUST immediately reflect the updated base price and recalculate the discounted price (`round_half_up(base_price * (1 - discount_percentage / 100), 2)`). Prices are NOT frozen at link creation time.
- **Deactivated or expired link access**: Any public request to a link that is manually deactivated or past the end of its expiration date (after 23:59:59 Argentina time on that date) MUST be blocked from viewing product details and prices, showing a clear "link unavailable/expired" notice.
- **Invalid or non-existent link identifier**: Accessing a URL with an unknown code MUST return a clear "not found" state without exposing admin controls or other clients' links. Repeated failed lookups from the same IP MUST be rate-limited.
- **Outdated client name in URL**: Accessing a link with a valid code but an outdated or altered name part (e.g., the client was renamed) MUST permanently redirect to the current URL instead of failing.
- **Invalid image upload**: An image over 5 MB, in an unsupported format, or beyond the 5-image limit MUST be rejected with a clear validation error, without discarding the other product data being saved.
- **Optional product fields omitted**: Creating or editing a product without optional metadata (SKU, size curve, minimum bundle quantity, colors, category, description, or images) MUST succeed cleanly and render gracefully without broken placeholders in the public view.

## Requirements

### Functional Requirements

- **FR-001**: System MUST support authentication via username and password restricted to two administrator accounts.
- **FR-002**: System MUST allow authenticated administrators to create, view, edit, pause, reactivate, soft-delete, and restore products in the base catalog. Product status lifecycle:
  - `active`: listed in the admin catalog, selectable for links, shown as available in links.
  - `paused`: listed in the admin catalog, selectable for links, shown as "No disponible" in links; can be set back to `active`.
  - `deleted`: hidden from the default admin catalog listing and from link product selection, shown as "No disponible" in existing links; visible under a "Deleted" filter and restorable (restored products return as `paused`).
  - Products MUST never be physically removed from storage.
- **FR-003**: System MUST store the following product attributes:
  - Required: name/model, brand/factory, base selling price, currency code (defaulting to ARS for MVP, structured to support additional currencies in the future), and active/availability status.
  - Optional: description, SKU/code, size curve, minimum bundle/curve quantity, colors, category, and up to 5 product images.
- **FR-003a**: Product images MUST be limited to 5 per product and 5 MB per file, in JPEG, PNG, WebP, or HEIC format. Uploads exceeding the count, size, or format limits MUST be rejected with a clear validation error. The first image (by admin-defined order) is the product's cover image. The system MUST generate optimized versions of each image for the public view and MUST NOT serve original uploads to public users.
- **FR-004**: System MUST allow authenticated administrators to create custom client links containing a client identifier/name, a selected subset of products from the base catalog, and an optional expiration date. The expiration is a calendar date (no time component); the link is valid through the end of that date (23:59:59) in `America/Argentina/Buenos_Aires` time.
- **FR-005**: System MUST generate a unique, non-guessable public URL for each custom client link, in the format `/c/<client-name>-<code>` (e.g., `/c/zapateria-lopez-k7m2x9pq`):
  - `<code>` is 8 random characters, lowercase, drawn from an alphabet that excludes visually ambiguous characters (no `0`/`o`, `1`/`l`/`i`). It is unique per link, assigned at creation, and never changes.
  - `<client-name>` is derived from the client label: lowercased, accents removed (`Zapatería Núñez` → `zapateria-nunez`), non-alphanumeric characters replaced by hyphens. It is decorative only.
  - Links MUST be resolved by `<code>` alone. A request whose `<client-name>` part does not match the current client label (e.g., after a rename) MUST redirect permanently to the current URL.
  - Failed lookups (unknown codes) MUST be rate-limited per client IP to make guessing codes impractical.
- **FR-006**: System MUST allow authenticated administrators to configure an individual percentage discount per product within each custom client link. Discounts MUST accept up to 2 decimal places (e.g., `12.5`, `12.75`); values with more than 2 decimal places MUST be rejected with a validation error.
- **FR-007**: System MUST enforce that every per-product discount percentage is within the inclusive range of `0%` to `60%`. System MUST reject values outside this range.
- **FR-008**: System MUST dynamically compute a product's final price on a client link from the product's current base selling price in the catalog and the discount percentage stored on that link, using exact decimal arithmetic (never floating point). The final price MUST be rounded to 2 decimal places (centavos) using round-half-up (e.g., `48237.505` → `48237.51`). Base selling prices are stored with 2 decimal places. Updates to a product's base selling price MUST immediately propagate to all existing links containing that product.
- **FR-009**: System MUST provide an administration panel listing all created custom client links with controls to view status (active, expired, deactivated), edit product selections/discounts/expiration dates, and manually deactivate/reactivate links.
- **FR-010**: System MUST allow unauthenticated public read-only access to active, non-expired custom client links without requiring client registration or login.
- **FR-011**: System MUST render discounted products (`discount > 0%`) in the public view with the current base price displayed as strikethrough text and the recalculated final discounted price rendered visually larger and more prominently.
- **FR-012**: System MUST render products that have been paused or deleted from the base catalog inside existing client links with a visible "No disponible" (unavailable) indicator and MUST sort all unavailable products to the end of the product list.
- **FR-013**: System MUST block access to product data on any client link that is manually deactivated or past its expiration date.
- **FR-014**: System MUST NOT expose administrative routes, other clients' links, or unauthenticated write capabilities to public users.

### Key Entities

- **Administrator**: Represents one of the two authorized internal users with username, securely stored password credential, and full access to catalog and link management.
- **Product**: Represents a catalog item sourced from a factory/brand. Attributes include name/model, brand/factory, base selling price (representing the representative's standard selling price), currency (currently ARS, stored per product for future multi-currency support), availability status (`active`, `paused`, or `deleted` — see FR-002 lifecycle), and optional descriptive fields (description, SKU, size curve, minimum bundle quantity, colors, category, image references).
- **Custom Client Link**: Represents a curated offer tailored for a specific client. Attributes include client label/name, unique immutable 8-character public code (plus a decorative name part derived from the client label, see FR-005), active/deactivated flag, optional expiration date, creation/update timestamps, and its associated list of Link Product Entries.
- **Link Product Entry**: Represents the association between a Custom Client Link and a Product, storing the per-product percentage discount (`0` to `60`, up to 2 decimal places) applicable exclusively within that client link. Final price is derived dynamically from the referenced Product's current base selling price and this discount percentage.

## Scope Boundaries & Confirmed Constraints

- **In Scope**:
  - Username/password authentication for two administrator accounts.
  - Manual CRUD management of the base multi-brand product catalog with ARS selling prices and currency field prepared for future multi-currency support.
  - Creation, editing, expiration scheduling, and manual deactivation of unique shareable client links.
  - Per-product percentage discounts (`0%`–`60%`) per link with live propagation of base price updates.
  - Public, login-free, read-only client catalog view with strikethrough base price + larger discounted price and bottom-sorted "No disponible" handling for paused/deleted products.
- **Out of Scope**:
  - Bulk product/price import via PDF or Excel files.
  - Shopping cart, pre-order builder, or WhatsApp order submission flow (planned for a future iteration).
  - Online payment processing, invoicing, and real-time inventory/stock control.
  - Client user accounts, registration, or PIN/password protection on public links.
  - Multi-tenant seller accounts beyond the two administrators.
  - Active multi-currency conversion logic (only the currency attribute is persisted for future extensibility).
- **Confirmed Constraints**:
  - Maximum allowed per-product discount is strictly `60%`.
  - Base price updates in the general catalog MUST propagate dynamically to all existing client links (prices are never frozen).
  - Success metrics (`SC-*`) are intentionally deferred for a later iteration per stakeholder direction.