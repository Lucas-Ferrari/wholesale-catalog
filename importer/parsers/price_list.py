"""
Price lists exported from a spreadsheet: ruled tables with a header row, one row per model and color.
"""

import re
from decimal import Decimal, InvalidOperation

import pdfplumber
import pypdfium2 as pdfium

from catalog.pricing import final_price
from importer.pdfimages import placed_images, to_jpeg
from importer.staging import PRICE_LIST, ParseResult, StagedRow

HEADERS = {
    "FOTO": "photo",
    "CODIGO": "code",
    "COLOR": "color",
    "CURVA": "curve",
    "ENTREGA": "delivery",
    "PRECIO": "list",
    "DTO": "discount",
    "PRECIO FINAL": "final",
}
REQUIRED = {"code", "list", "final"}
UNIT = Decimal("1")


def _header_name(cell: str | None) -> str:
    return " ".join((cell or "").upper().replace("Ó", "O").split())


def _columns(cells: list[str | None]) -> dict[str, int] | None:
    found = {HEADERS[name]: i for i, cell in enumerate(cells) if (name := _header_name(cell)) in HEADERS}
    return found if REQUIRED <= found.keys() else None


def join_wrapped(cell: str | None, *, cut_words: bool = False) -> str:
    """
    Rejoin a wrapped cell. `cut_words` also repairs colors the spreadsheet cut in the middle
    ("MOSTAZ" + "A"); not for codes, where a trailing letter is its own word ("RUNNER" + "D").
    """
    text = previous = ""
    for part in (line.strip() for line in (cell or "").splitlines()):
        if not part:
            continue
        cut_word = cut_words and (len(part) == 1 or re.search(r"/[A-ZÑ]{1,3}$", previous))
        separator = "" if not text or text.endswith(("-", "/")) or cut_word else " "
        text += separator + part
        previous = part
    return text


def parse_amount(cell: str | None) -> Decimal | None:
    """'$ 48.237,50' -> Decimal('48237.50'). None when the cell is not an amount."""
    text = re.sub(r"[\s$]", "", cell or "")
    if not re.fullmatch(r"\d{1,3}(\.\d{3})*(,\d{1,2})?|\d+(,\d{1,2})?", text):
        return None
    return Decimal(text.replace(".", "").replace(",", ".")).quantize(Decimal("0.01"))


def parse_discount(cell: str | None) -> Decimal | None:
    text = re.sub(r"[\s%]", "", cell or "").replace(",", ".")
    if not text:
        return Decimal("0")
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    return value if value.is_finite() and 0 <= value < 100 else None


class PriceListParser:
    def accepts(self, pdf: pdfplumber.PDF) -> bool:
        for page in pdf.pages[:2]:
            if any(_columns(row) for table in page.extract_tables() for row in table):
                return True
        return False

    def parse(self, pdf: pdfplumber.PDF, document: pdfium.PdfDocument, source: str) -> ParseResult:
        result = ParseResult(PRICE_LIST)
        columns: dict[str, int] | None = None
        line = ""
        for number, page in enumerate(pdf.pages, start=1):
            images = list(placed_images(document[number - 1]))
            tables = page.find_tables()
            if not tables and (page.extract_text() or "").strip():
                result.warnings.append(f"{source}, página {number}: hay texto pero no una tabla; no se leyó.")
            for table in tables:
                for table_row, cells in zip(table.rows, table.extract(), strict=True):
                    if header := _columns(cells):
                        columns = header
                        continue
                    filled = [c for c in cells if c and c.strip()]
                    if not filled:
                        continue
                    if len(filled) == 1 and not re.search(r"\d\d", filled[0]):
                        line = join_wrapped(filled[0])
                        continue
                    if columns is None:
                        result.warnings.append(f"{source}, página {number}: fila antes del encabezado, sin leer.")
                        continue
                    row = self._row(cells, columns, source, number, line)
                    if row is None:
                        result.warnings.append(f"{source}, página {number}: fila sin código, sin leer.")
                        continue
                    if "photo" in columns and (box := table_row.cells[columns["photo"]]):
                        self._attach_photos(row, box, images, result)
                    result.rows.append(row)
            page.close()
        return result

    def _row(
        self, cells: list[str | None], columns: dict[str, int], source: str, page: int, line: str
    ) -> StagedRow | None:
        def cell(name: str) -> str | None:
            index = columns.get(name)
            return None if index is None else cells[index]

        code = join_wrapped(cell("code"))
        if not code:
            return None
        row = StagedRow(
            kind=PRICE_LIST,
            source=source,
            page=page,
            code=code,
            color=re.sub(r"\s*/\s*", "/", join_wrapped(cell("color"), cut_words=True)),
            line=line,
            size_curve=join_wrapped(cell("curve")),
            sold_out="AGOTADO" in join_wrapped(cell("delivery")).upper(),
            list_price=parse_amount(cell("list")),
            discount_pct=parse_discount(cell("discount")),
            final_amount=parse_amount(cell("final")),
        )
        if not row.list_price or not row.final_amount or row.discount_pct is None:
            row.problems.append("No se pudo leer el precio o el descuento.")
        else:
            expected = final_price(row.list_price, row.discount_pct)
            # Lists print whole pesos, so compare at that precision.
            if expected.quantize(UNIT, "ROUND_HALF_UP") != row.final_amount.quantize(UNIT, "ROUND_HALF_UP"):
                row.problems.append("El importe con descuento no coincide con el precio menos el descuento.")
        return row

    def _attach_photos(self, row: StagedRow, box: tuple, images: list, result: ParseResult) -> None:
        left, top, right, bottom = box
        for placed in images:
            x, y = placed.center
            if left <= x <= right and top <= y <= bottom and (bitmap := placed.bitmap()):
                key, data = to_jpeg(bitmap)
                result.photos[key] = data
                row.photos.append(key)
