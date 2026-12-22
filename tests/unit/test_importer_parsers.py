"""Parsers read synthetic PDFs into the shared staged rows (spec 006 FR-002..FR-007)."""

from decimal import Decimal

import pytest

from importer.codes import match_key
from importer.parsers import ImportFileError, parse_pdf
from importer.parsers.price_list import join_wrapped, parse_amount, parse_discount
from importer.staging import PHOTO_CATALOG, PRICE_LIST, StagedRow
from tests.support.supplier_pdfs import Row, photo_catalog_pdf, price_list_pdf, text_pdf


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("$ 48.237,50", "48237.50"),
        ("$1 2.345", "12345.00"),
        ("$31.415", "31415.00"),
        ("900", "900.00"),
        ("", None),
        ("consultar", None),
        ("$ 1.5", None),
    ],
)
def test_parse_amount(text, expected):
    assert parse_amount(text) == (None if expected is None else Decimal(expected))


@pytest.mark.parametrize(
    ("text", "expected"),
    [("15%", "15"), ("", "0"), (None, "0"), ("12,5 %", "12.5"), ("abc", None), ("150%", None), ("NaN", None)],
)
def test_parse_discount(text, expected):
    assert parse_discount(text) == (None if expected is None else Decimal(expected))


@pytest.mark.parametrize(
    ("cell", "cut_words", "expected"),
    [
        ("VERDE\nMOSTAZ\nA", True, "VERDE MOSTAZA"),
        ("NEGRO/DO\nRADO", True, "NEGRO/DORADO"),
        ("MARINO/\nOFF\nWHITE", True, "MARINO/OFF WHITE"),
        ("RUNNER\nD", False, "RUNNER D"),
        ("AB12-\n345", False, "AB12-345"),
    ],
)
def test_join_wrapped(cell, cut_words, expected):
    assert join_wrapped(cell, cut_words=cut_words) == expected


@pytest.mark.parametrize(
    ("one", "other"),
    [("ZAP MH QA-07", "ZAP QA07"), ("ZAP MH QA 07", "qa07"), ("BOT 90XY H", "BOT 90XY  H")],
)
def test_codes_match_across_spellings(one, other):
    assert match_key(one) == match_key(other)


def test_codes_keep_distinct_models_apart():
    assert match_key("ZAP AZ T QA01") != match_key("ZAP AZ H QA01")


def test_price_list_rows_titles_and_photos():
    data = price_list_pdf(
        [
            ("URBANA HOMBRE", [Row("ZAP MH\nQA01", "PRETO\nGRIS"), Row("ZAP MH\nQA02", delivery="AGOTADO")]),
            ("MONTAÑA", [Row("TR ZZ9", discount="", final="$ 10.000", curve="35/40\nx 12")]),
        ]
    )
    result = parse_pdf(data, "lista.pdf")

    assert result.kind == PRICE_LIST
    assert [(r.code, r.line, r.sold_out) for r in result.rows] == [
        ("ZAP MH QA01", "URBANA HOMBRE", False),
        ("ZAP MH QA02", "URBANA HOMBRE", True),
        ("TR ZZ9", "MONTAÑA", False),
    ]
    first, _, last = result.rows
    assert (first.color, first.size_curve) == ("PRETO GRIS", "39/45")
    assert (first.list_price, first.discount_pct, first.final_amount) == (
        Decimal("10000.00"),
        Decimal("20"),
        Decimal("8000.00"),
    )
    assert (last.discount_pct, last.size_curve) == (Decimal("0"), "35/40 x 12")
    assert all(len(r.photos) == 1 and r.photos[0] in result.photos for r in result.rows)
    assert not any(r.problems for r in result.rows)


def test_price_list_flags_wrong_and_unreadable_amounts():
    data = price_list_pdf([("LINEA", [Row("QA1", final="$ 9.000"), Row("QA2", price="consultar")])], photos=False)
    wrong, unreadable = parse_pdf(data, "lista.pdf").rows
    assert "no coincide" in wrong.problems[0]
    assert unreadable.list_price is None
    assert "No se pudo leer" in unreadable.problems[0]


def test_photo_catalog_reads_codes_and_skips_decoration():
    result = parse_pdf(photo_catalog_pdf([("ZAP MH QA-01", 2), ("BOT 90XY H", 1)]), "fotos.pdf")
    assert result.kind == PHOTO_CATALOG
    assert [(r.code, len(r.photos), r.page) for r in result.rows] == [("ZAP MH QA-01", 2, 2), ("BOT 90XY H", 1, 3)]


@pytest.mark.parametrize("data", [b"not a pdf", text_pdf(""), text_pdf("hola")])
def test_unusable_files_are_refused(data):
    with pytest.raises(ImportFileError):
        parse_pdf(data, "malo.pdf")


def test_staged_row_round_trips_through_json():
    row = StagedRow(kind=PRICE_LIST, source="a.pdf", page=1, code="QA1", list_price=Decimal("10.50"))
    assert row.to_json()["list_price"] == "10.50"
    assert StagedRow.from_json(row.to_json()) == row
