"""
One interface for every source format (constitution VI).
"""

import io
from typing import Protocol

import pdfplumber
import pypdfium2 as pdfium

from importer.staging import ParseResult

MAX_PAGES = 300


class ImportFileError(Exception):
    """The file cannot be imported; the message is shown to the administrator."""


class Parser(Protocol):
    def accepts(self, pdf: pdfplumber.PDF) -> bool: ...

    def parse(self, pdf: pdfplumber.PDF, document: pdfium.PdfDocument, source: str) -> ParseResult: ...


def parse_pdf(data: bytes, source: str) -> ParseResult:
    from .photo_catalog import PhotoCatalogParser
    from .price_list import PriceListParser

    parsers: tuple[Parser, ...] = (PriceListParser(), PhotoCatalogParser())  # most specific first
    try:
        document = pdfium.PdfDocument(data)
        if len(document) > MAX_PAGES:
            raise ImportFileError(f"«{source}» tiene más de {MAX_PAGES} páginas.")
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for parser in parsers:
                if parser.accepts(pdf):
                    return parser.parse(pdf, document, source)
    except ImportFileError:
        raise
    except Exception as exc:  # the PDF libraries raise many unrelated types on broken files
        raise ImportFileError(f"No se pudo leer «{source}»: no es un PDF válido o está protegido.") from exc
    raise ImportFileError(
        f"«{source}» no tiene una lista de precios ni códigos de modelo en texto. "
        "Si es un PDF escaneado, no se puede importar."
    )
