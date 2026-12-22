"""
Synthetic supplier PDFs: same layout as the real ones, invented models and prices.
"""

import io
from collections.abc import Sequence
from dataclasses import dataclass

from PIL import Image, ImageDraw
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

COLUMNS = ["FOTO", "CODIGO", "COLOR", "CURVA", "ENTREGA", "PRECIO", "DTO", "PRECIO\nFINAL"]
WIDTHS = [90, 80, 70, 50, 70, 60, 30, 60]
ROW_HEIGHT = 46


@dataclass
class Row:
    code: str
    color: str = "NEGRO"
    price: str = "$ 10.000"
    discount: str = "20%"
    final: str = "$ 8.000"
    curve: str = "39/45"
    delivery: str = "ENTREGA\nINMEDIATA"


def shoe(color: tuple[int, int, int] = (180, 40, 40), size=(400, 260), transparent: bool = True) -> Image.Image:
    """A cut-out with some texture, so it is not mistaken for a flat shadow or logo."""
    image = Image.new("RGBA", size, (0, 0, 0, 0 if transparent else 255))
    draw = ImageDraw.Draw(image)
    width, height = size
    draw.ellipse((width * 0.1, height * 0.2, width * 0.9, height * 0.8), fill=(*color, 255))
    draw.rectangle((width * 0.2, height * 0.6, width * 0.8, height * 0.75), fill=(235, 235, 235, 255))
    return image


def price_list_pdf(sections: Sequence[tuple[str, Sequence[Row]]], *, photos: bool = True) -> bytes:
    """One page: a title row, the header and the rows of each section."""
    buffer = io.BytesIO()
    lines = sum(len(rows) + 1 for _, rows in sections) + 1
    height = lines * ROW_HEIGHT + 80
    canvas = Canvas(buffer, pagesize=(sum(WIDTHS) + 80, height))
    top = height - 40
    header_done = False
    count = 0

    def line(cells: list[str], top: float, merged: bool = False) -> None:
        left = 40
        widths = [sum(WIDTHS)] if merged else WIDTHS
        for text, width in zip(cells, widths, strict=True):
            canvas.rect(left, top - ROW_HEIGHT, width, ROW_HEIGHT)
            canvas.setFont("Helvetica", 8)
            for index, part in enumerate(text.split("\n")):
                canvas.drawString(left + 4, top - 14 - index * 10, part)
            left += width

    for title, rows in sections:
        line([title], top, merged=True)
        top -= ROW_HEIGHT
        if not header_done:
            line(COLUMNS, top)
            top -= ROW_HEIGHT
            header_done = True
        for row in rows:
            line(["", row.code, row.color, row.curve, row.delivery, row.price, row.discount, row.final], top)
            if photos:
                count += 1
                picture = ImageReader(shoe((40 + count * 37 % 200, 60, 90)))
                canvas.drawImage(picture, 45, top - ROW_HEIGHT + 4, 80, ROW_HEIGHT - 8, mask="auto")
            top -= ROW_HEIGHT
    canvas.showPage()
    canvas.save()
    return buffer.getvalue()


def photo_catalog_pdf(pages: Sequence[tuple[str, int]]) -> bytes:
    """A cover, then one page per (code, number of shoes), with a logo and an ambience photo to ignore."""
    buffer = io.BytesIO()
    canvas = Canvas(buffer, pagesize=(960, 540))
    canvas.setFont("Helvetica", 40)
    canvas.drawString(100, 270, "COLECCION SPORT")
    canvas.showPage()
    for number, (code, shoes) in enumerate(pages):
        canvas.setFont("Helvetica", 22)
        canvas.drawString(100, 470, code)
        for index in range(shoes):
            picture = ImageReader(shoe((30 + number * 50 % 200, 40 + index * 80, 120)))
            canvas.drawImage(picture, 60 + index * 300, 150, 280, 180, mask="auto")
            canvas.setFont("Helvetica", 16)
            canvas.drawString(150 + index * 300, 130, f"COLOR {index}")
        logo = Image.new("RGBA", (400, 160), (0, 0, 0, 255))
        canvas.drawImage(ImageReader(logo), 820, 20, 100, 40, mask="auto")
        canvas.drawImage(ImageReader(shoe((10, 90, 10), (300, 800), transparent=False)), 0, 0, 40, 540)
        canvas.showPage()
    canvas.save()
    return buffer.getvalue()


def text_pdf(text: str) -> bytes:
    buffer = io.BytesIO()
    canvas = Canvas(buffer)
    if text:
        canvas.drawString(100, 400, text)
    canvas.showPage()
    canvas.save()
    return buffer.getvalue()
