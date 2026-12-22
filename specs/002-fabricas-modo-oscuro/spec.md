# Feature Specification: Factories (Fábricas) & Client Dark Mode

**Feature Branch**: `002-fabricas-modo-oscuro`

**Created**: 2026-12-17

**Status**: Draft

**Input**: User description: "Fábricas y modo oscuro. Builds on the 001 wholesale catalog MVP. (1) Factory (Fábrica) becomes its own entity and REPLACES the product's free-text "marca / fábrica" field: one factory = one brand. Each product belongs to exactly one factory, chosen from a list in the product form (with the option to create a new factory from there). Factory fields kept super simple: name (unique) plus optional contact/phone and notes. Existing products must be migrated automatically: one factory per distinct existing brand value, products assigned to it, no data lost. (2) The factory is ADMIN-ONLY: it must never appear on the public client link page (clients must not learn the supplier and buy direct); the brand line disappears from client cards. (3) Bulk entry: on a factory's admin page, a table to add several products at once (name, base price, SKU, size curve, colors; photos added later on each product), and on the product list an action "Asignar fábrica" to move many selected products to one factory at once; product list can be filtered and searched by factory. (4) Dark mode on the public client page: follows the phone's light/dark setting automatically, plus a toggle button that switches theme and is remembered on that device; with JavaScript disabled the automatic mode still works and the page stays readable. Out of scope: price increase per factory, imports from Excel/PDF, showing a brand to clients."

## Clarifications

### Session 2026-12-17

Decisions taken with the administrator before writing this spec:

- Q: How do factory and brand relate? → A: One factory = one brand. The Factory entity replaces the product's free-text "marca / fábrica" field.
- Q: Should clients see the factory on their catalog page? → A: No. The factory is visible only in the admin, so clients cannot buy directly from the supplier. Client cards no longer show any brand.
- Q: How should several products be added to one factory? → A: Both: a multi-row product table on the factory's admin page (photos added later per product) and an "Asignar fábrica" bulk action on the product list.
- Q: How should dark mode work on the client page? → A: Follows the phone's light/dark setting automatically, plus a toggle button whose choice is remembered on that device.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Register factories and assign each product to one (Priority: P1)

As an Administrator, I want to register each factory once (name, plus optional contact and notes) and pick it from a list when creating or editing a product, instead of retyping the brand on every product, so that the catalog has consistent factory names and I can see which products come from each supplier.

**Why this priority**: Everything else in this feature (bulk entry, bulk assignment, filtering) depends on factories existing as their own records. It also removes the daily friction and the typos ("Nike" vs "nike ") of the free-text field.

**Independent Test**: An administrator creates a factory, creates a product choosing that factory from the list, creates another factory directly from the product form, and filters the product list by factory. Existing products are already linked to factories created from their old brand text.

**Acceptance Scenarios**:

1. **Given** an authenticated administrator, **When** they create a factory with a name and optionally a contact/phone and notes, **Then** the factory is saved and becomes selectable in every product form.
2. **Given** a factory named "Calzados Sur" already exists, **When** an administrator tries to create another factory named "calzados sur " (different case or surrounding spaces), **Then** the system rejects it with a clear "Ya existe una fábrica con ese nombre." error.
3. **Given** an administrator creating or editing a product, **When** they open the factory field, **Then** they can search the existing factories by name and pick one, and the product cannot be saved without a factory.
4. **Given** an administrator creating a product whose factory is not registered yet, **When** they use the "add factory" option next to the factory field, **Then** they can create the factory without leaving the product form and it is selected automatically.
5. **Given** the catalog contained products before this feature with brand text values such as "Calzados Sur", "calzados sur" and "Pampa", **When** the system is upgraded, **Then** exactly one factory exists per distinct value (ignoring case and surrounding spaces), every product is assigned to the factory matching its old brand text, and no product, price, image or link entry is lost or changed.
6. **Given** factories with products, **When** an administrator views the product list, **Then** they can filter by factory, search by factory name, and see the factory of each product as a column.
7. **Given** a factory with at least one product in any status (active, paused or deleted), **When** an administrator tries to delete the factory, **Then** the system refuses and explains that it still has products; a factory with no products can be deleted.

---

### User Story 2 - Keep the factory hidden from clients (Priority: P1)

As an Administrator, I want the factory never to appear on the page my clients open from WhatsApp, so that clients cannot identify my suppliers and buy from them directly.

**Why this priority**: This is a commercial protection, not a cosmetic choice. Today the brand/factory text is printed on every client card, so the leak already exists and must be closed together with the factory change.

**Independent Test**: Open any client link in a browser, read the visible page, view the page source and the WhatsApp link preview, and confirm no factory name, contact or note appears anywhere.

**Acceptance Scenarios**:

1. **Given** a client link containing products from several factories, **When** the client opens it, **Then** each product card shows the product name, photo, prices, discount and specs, but no factory or brand name.
2. **Given** any public page (active link, unavailable link, not found, too many requests), **When** its full content is inspected, including page source, image descriptions and the link preview metadata used by messaging apps, **Then** no factory name, contact or note is present.

---

### User Story 3 - Add many products to a factory at once (Priority: P2)

As an Administrator receiving a new price list from a factory, I want to type several products in one table on that factory's page and save them together, and to move many existing products to a factory in one step, so that loading a new collection takes minutes instead of one form per product.

**Why this priority**: It is the main time saver the administrator asked for, but the catalog already works product by product, so it builds on Story 1 rather than being required for it.

**Independent Test**: On a factory's page, add 10 products in the table (name, base price, SKU, size curve, colors) and save once; all 10 appear in the product list under that factory, active and without photos. Then select 5 products of another factory in the product list and use "Asignar fábrica" to move them.

**Acceptance Scenarios**:

1. **Given** an administrator on a factory's page, **When** they fill several rows of the product table with at least name and base price per row (SKU, size curve and colors optional) and save, **Then** every row becomes a new active product in ARS assigned to that factory, with no images.
2. **Given** the product table with one valid row and one row with an invalid base price (e.g., 0 or empty), **When** the administrator saves, **Then** nothing is saved, the invalid row shows the same price error as the normal product form, and the rows already typed are kept so the administrator only fixes the error.
3. **Given** a factory with existing products, **When** the administrator opens its page, **Then** the table lists its non-deleted products (so the administrator sees what is already loaded) and offers empty rows to add new ones.
4. **Given** a new product created from the factory table, **When** the administrator opens it, **Then** they can add photos, description, category and the other optional fields exactly as with any product.
5. **Given** an administrator who selected several products in the product list, **When** they run "Asignar fábrica", choose a factory and confirm, **Then** all selected products move to that factory, the system reports how many were changed, and nothing else on those products (price, status, images, link entries) changes.
6. **Given** an administrator who started "Asignar fábrica", **When** they cancel at the factory selection step, **Then** no product changes.

---

### User Story 4 - Dark mode on the client page (Priority: P3)

As a Client opening my catalog link on my phone at night, I want the page to match my phone's dark mode and to be able to switch between light and dark myself, so that it is comfortable to read in any light.

**Why this priority**: It improves comfort and perceived quality of the sales surface, but the catalog is fully usable without it.

**Independent Test**: Open a client link on a phone set to dark mode (page shows dark), switch to light with the toggle, reload (stays light), then repeat with JavaScript disabled (page follows the phone setting and stays readable, toggle not offered).

**Acceptance Scenarios**:

1. **Given** a phone set to dark mode and no previous choice on that device, **When** the client opens a link, **Then** the page is shown in the dark theme from the first paint (no flash of the light theme).
2. **Given** a phone set to light mode and no previous choice, **When** the client opens a link, **Then** the page is shown in the light theme.
3. **Given** a client viewing a link, **When** they press the theme toggle, **Then** the page switches theme immediately and keeps that choice for every link and every later visit on the same device and browser, regardless of the phone's setting.
4. **Given** a browser with JavaScript disabled, **When** the client opens a link, **Then** the page follows the phone's setting, all products, prices and the "No disponible" indicator are readable, and no non-working toggle is shown.
5. **Given** either theme, **When** a client views a link, **Then** the struck-through base price, the larger final price, the discount tag and the "No disponible" indicator remain clearly distinguishable, and product photos are shown unaltered.
6. **Given** the unavailable, not found and too many requests pages, **When** they are opened on a device in dark mode or with a saved dark choice, **Then** they use the same theme as the catalog page.

---

### Edge Cases

- Brand text values in existing products that differ only by case or surrounding spaces ("Pampa", " pampa") become one factory; its name uses the most frequent original spelling (ties broken by the earliest-created product), trimmed.
- A product whose old brand text is empty or only spaces cannot exist today (brand is required), but if found during the upgrade it is assigned to a factory named "Sin fábrica" so the upgrade never fails or drops products.
- Factory names longer than the old brand limit (120 characters) are rejected with a clear error.
- Two administrators create the same factory name at the same moment: only one succeeds; the other gets the duplicate-name error.
- Running "Asignar fábrica" with products already in the target factory: they are counted as unchanged, not as errors.
- Running "Asignar fábrica" on deleted products: allowed (they keep their deleted status), so restored products come back under the right factory.
- Deleted products do not appear in the factory page's product table, but they still prevent deleting the factory.
- A client's browser does not let pages remember settings (private mode, strict privacy settings): the toggle still switches theme for the current page view; the choice simply isn't remembered, and the next visit follows the phone setting again.
- The client changes the phone's setting after having pressed the toggle: the saved choice wins on that device until the client presses the toggle again.

## Requirements *(mandatory)*

### Functional Requirements

**Factories**

- **FR-201**: System MUST provide a Factory record with a required name (1–120 characters, trimmed) and optional contact/phone and notes. Factory names MUST be unique ignoring case and surrounding spaces.
- **FR-202**: Every product MUST belong to exactly one factory. The product's free-text "marca / fábrica" field MUST be removed and replaced by the factory selection; a product MUST NOT be saved without a factory.
- **FR-203**: The factory field in the product form MUST let the administrator search factories by name and create a new factory without leaving the product form.
- **FR-204**: The upgrade MUST create one factory per distinct existing brand value (case- and space-insensitive, naming rule in Edge Cases), assign every existing product to its factory, and MUST NOT modify any other product data, image, link or link entry. The upgrade MUST run only after a verified database backup (constitution, Development Workflow).
- **FR-205**: Administrators MUST be able to list, create, edit and delete factories in the admin. The factory list MUST show each factory's name, contact and number of non-deleted products, and MUST be searchable by name.
- **FR-206**: System MUST refuse to delete a factory that still has products in any status, with a message saying so.
- **FR-207**: The product list MUST show each product's factory, allow filtering by factory, and include the factory name in its search. The product search used when adding products to a client link MUST also match factory names.

**Factory visibility**

- **FR-208**: No public page or public response (HTML, image descriptions, link preview metadata, headers) MUST contain a factory's name, contact or notes. Client product cards MUST NOT show any brand or factory line.

**Bulk entry**

- **FR-209**: A factory's admin page MUST include a product table that lists the factory's non-deleted products and offers at least 3 empty rows (with a way to add more) to create products with name, base price, SKU, size curve and colors. New rows MUST create active products in ARS assigned to that factory, without images.
- **FR-210**: Products created or edited from the factory table MUST follow exactly the same validation rules as the product form (required name, base price greater than 0 with 2 decimals, field lengths). If any row is invalid, the whole save MUST be rejected, the errors MUST be shown on the offending rows, and the typed rows MUST be kept.
- **FR-211**: The product list MUST offer an "Asignar fábrica" action that, for the selected products, asks the administrator to choose one factory, then confirms, assigns all selected products to it, and reports how many products changed. The action MUST change only the factory of those products. Cancelling MUST change nothing.

**Client dark mode**

- **FR-212**: Every public page MUST offer a light and a dark theme. Without a saved choice, the theme MUST follow the device's light/dark preference, and this MUST work with JavaScript disabled.
- **FR-213**: Public pages MUST offer a theme toggle when JavaScript is available. Pressing it MUST switch the theme immediately and store the choice on the device; a stored choice MUST take precedence over the device preference on later visits to any link. When JavaScript is unavailable the toggle MUST NOT be shown.
- **FR-214**: The stored choice MUST be applied before the page is first displayed, so a client with a saved choice never sees the other theme flash.
- **FR-215**: In both themes, text and price elements MUST meet WCAG 2.1 AA contrast (4.5:1 for normal text, 3:1 for large text and UI components such as the discount tag and toggle), and the toggle MUST be operable by keyboard and announce its purpose to screen readers.
- **FR-216**: The theme feature MUST NOT send the client's choice to the server or add any data-writing public endpoint; public routes stay read-only (constitution IV).

### Key Entities *(include if feature involves data)*

- **Factory (Fábrica)**: A supplier whose name also serves as the brand of its products. Attributes: name (unique, case-insensitive), optional contact/phone, optional notes, creation/update timestamps. Has many products. Visible to administrators only.
- **Product** *(changed from 001)*: Loses its free-text brand/factory attribute and instead belongs to exactly one Factory. All other attributes and the status lifecycle are unchanged.
- **Client theme choice**: Not stored by the system. A light/dark preference kept only on the client's own device and browser.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-201**: An administrator can load 10 new products (name, price, SKU, size curve, colors) for one factory in under 5 minutes using the factory's product table, with a single save.
- **SC-202**: After the upgrade, 100% of existing products have a factory, the number of factories equals the number of distinct brand values (ignoring case and spaces), and the count of products, images, links and link entries is identical to before.
- **SC-203**: Moving 20 selected products to another factory takes one action and under 30 seconds.
- **SC-204**: Across every public page, a search of the full response for each factory's name, contact and notes finds 0 matches.
- **SC-205**: On a phone in dark mode, the client page appears dark on the first view without any visible flash of the light theme, and a toggled choice is still applied after closing and reopening the browser.
- **SC-206**: With JavaScript disabled, all products, prices and availability indicators on a client link are fully readable in both device settings (light and dark).
- **SC-207**: Every text and price element passes WCAG 2.1 AA contrast in both themes.

## Assumptions

- The two existing administrators are the only users of the factory screens; no per-factory permissions are needed.
- Factory contact/phone is free text (no format validation), since suppliers share numbers, WhatsApp handles and emails inconsistently.
- New products created from the factory table start as active, like products created from the normal form. Price, status and photos can be adjusted afterwards per product.
- The administrator panel already has its own light/dark theme from the admin framework; this feature only adds dark mode to the public client pages.
- The demo data command is updated to create demo factories instead of brand text; this is an implementation detail and not user-facing.
- Dependencies: builds on feature 001 (products, product statuses, client links, public pages). The upgrade relies on the continuous off-site database backup already in place.
- Out of scope: price increases per factory, imports from Excel/PDF, showing any brand to clients, factory-level discounts, and recording client visits.
