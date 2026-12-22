"""
Photo catalogs: one model per page, its code in large type and the product cut-outs as separate images.
"""

import re

import pdfplumber
import pypdfium2 as pdfium

from importer.pdfimages import content_box, is_decoration, is_opaque, placed_images, to_jpeg
from importer.staging import PHOTO_CATALOG, ParseResult, StagedRow

# A code starts with a product-type prefix or carries digits.
CODE_SHAPE = re.compile(r"^(ZAP|BOT|TR)\b|\d")
MIN_PIXELS_SIDE = 150  # smaller images are icons and leftovers
MIN_CONTENT_SIDE = 100  # a large transparent canvas holding only a small badge
TITLE_AREA = 0.25  # the code sits in the top quarter; color captions can be set in larger type
EDGE = 0.015


def page_code(page: pdfplumber.page.Page) -> str:
    """The largest type at the top of the page, if it looks like a model code."""
    words = [w for w in page.extract_words(extra_attrs=["size"]) if w["top"] < TITLE_AREA * page.height]
    if not words:
        return ""
    largest = max(word["size"] for word in words)
    title = [word for word in words if word["size"] >= largest - 1]
    title.sort(key=lambda word: (round(word["top"] / 5), word["x0"]))
    code = " ".join(word["text"] for word in title)
    return code if len(code) <= 40 and CODE_SHAPE.search(code.upper()) else ""


class PhotoCatalogParser:
    def accepts(self, pdf: pdfplumber.PDF) -> bool:
        return any(page_code(page) for page in pdf.pages)

    def parse(self, pdf: pdfplumber.PDF, document: pdfium.PdfDocument, source: str) -> ParseResult:
        result = ParseResult(PHOTO_CATALOG)
        for number, page in enumerate(pdf.pages, start=1):
            code = page_code(page)
            if code:
                row = StagedRow(kind=PHOTO_CATALOG, source=source, page=number, code=code)
                self._attach_photos(row, document[number - 1], result)
                result.rows.append(row)
            page.close()
        return result

    def _attach_photos(self, row: StagedRow, page: pdfium.PdfPage, result: ParseResult) -> None:
        width, height = page.get_size()
        found = []
        for placed in placed_images(page):
            x, y = placed.center
            if not (0 <= x <= width and 0 <= y <= height):
                continue
            if min(placed.pixel_size()) < MIN_PIXELS_SIDE:
                continue
            bitmap = placed.bitmap()
            if bitmap is None or is_decoration(bitmap):
                continue
            box = content_box(bitmap)
            if not box or min(box[2] - box[0], box[3] - box[1]) < MIN_CONTENT_SIDE:
                continue
            # An ambience photo bleeds off the top and the bottom. Cut-outs may too, but are transparent.
            if placed.top <= EDGE * height and placed.bottom >= (1 - EDGE) * height and is_opaque(bitmap):
                continue
            key, data = to_jpeg(bitmap)
            result.photos[key] = data
            found.append((round(y / 100), x, key))
        row.photos = list(dict.fromkeys(key for _, _, key in sorted(found)))
