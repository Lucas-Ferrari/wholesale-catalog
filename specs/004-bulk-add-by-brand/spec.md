# Feature Specification: Build Client Links by Brand or Line

**Feature Branch**: `004-bulk-add-by-brand`
**Created**: 2026-12-21
**Status**: Ready for Planning
**Input**: "Necesito poder armar catálogos seleccionando líneas o marcas y no cada producto a mano. Si tengo
300-400 productos no puedo hacer clic en cada uno. Quiero armar un link para un cliente y agregarle un
catálogo con todos los productos de una marca."

Terms: **marca** is `Product.brand`; **línea** is the existing `Product.category` field.

## User Scenarios & Testing

### User Story 1 - Add a whole brand or line to a link (P1)

On the add or change form of a client link, the administrator picks one or more brands and/or lines and
one discount percentage, and saves.

1. **Given** brand A has active, paused and deleted products, **When** A is selected and saved, **Then**
   only the active ones are added, with the chosen discount, and a message says how many were added.
2. **Given** the link already has some of A's products, **When** A is added with another discount,
   **Then** those rows keep their discount and position and nothing is duplicated.
3. **Given** a brand and a line are selected, **Then** every active product of either is added once.
4. **Given** a new link with no rows, **When** only a brand or line is selected, **Then** it is created.
5. **Given** a discount below 0, above 60 or with more than 2 decimals, **Then** nothing is saved and the
   same messages as for a row are shown.

### User Story 2 - Work with a link of 400+ products (P1)

1. **Given** a link with 450 products, **When** it is opened and saved as is, **Then** it saves.
2. **Given** that link, **When** a discount is changed or a row removed on any page, **Then** only that row
   changes.

## Requirements

- **FR-001**: The form MUST offer the brands and lines that have at least one active product.
- **FR-002**: The bulk discount is 0-60, up to 2 decimals, default 0, and applies only to added rows.
- **FR-003**: "Agregá al menos un producto." MUST take the selection into account.
- **FR-004**: The selection is a **snapshot**: products that join a brand or line later are not added. The
  form MUST say so.
- **FR-005**: The products list of a link MUST be paginated so that a save stays under Django's request
  field limit and page load does not grow with the link size.
- **FR-006**: Prices are still computed on request by `catalog.pricing` (constitution II).

## Edge Cases

- Rows removed by hand in the same save as their brand is selected: the removal is applied first and the
  brand then adds them again with the bulk discount ("all active products of the brand end up in the link").
- A row added by hand in the same save wins over the bulk selection (its discount is kept).
- Removing every row of one page is allowed when other pages still have products.
- Changing page reloads the form, so unsaved edits are lost. The form says to save first.

## Out of Scope

Model changes, imports, automatic sync with a brand, removing by brand, the public page.

## Success Criteria

- A link with all products of a 400-product brand is built with one selection and one save.
