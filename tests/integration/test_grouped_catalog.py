"""specs/005-grouped-client-view: group cards, one group, "Ver todo" and the single-group case."""

import gzip
import html as html_lib
import re
from urllib.parse import urlencode

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from catalog.models import Product, ProductImage

pytestmark = pytest.mark.django_db


def _get(client, path: str) -> str:
    response = client.get(path)
    assert response.status_code == 200
    return response.content.decode()


def _names(html: str) -> list[str]:
    return re.findall(r'<h[23] class="card__name">([^<]+)</h[23]>', html)


def _group_titles(html: str) -> list[str]:
    return re.findall(r'<h2 class="group-card__title">([^<]+)</h2>', html)


def _headings(html: str) -> list[str]:
    return re.findall(r'<h2 class="group__title">([^<]+)</h2>', html)


def _href(path: str, brand: str, line: str) -> str:
    return f"{path}?{urlencode({'marca': brand, 'linea': line})}"


@pytest.fixture
def link(make_product, make_link, make_factory):
    """One brand with two lines, plus a brand without a line."""
    products = [
        make_product(name="Urbana 1", factory=make_factory("Sur"), category="Urbanas"),
        make_product(name="Bota 1", factory=make_factory("Sur"), category="Botas", status=Product.Status.PAUSED),
        make_product(name="Bota 2", factory=make_factory("Sur"), category="Botas", base_price="1000.00"),
        make_product(name="Suelta", factory=make_factory("Álamo")),
    ]
    return make_link(items=[(product, "10") for product in products])


def test_several_groups_show_one_card_each_and_no_prices(client, link):
    html = _get(client, link.public_path)

    # By brand then line, ignoring accents; the brand alone when there is no line.
    assert _group_titles(html) == ["Álamo", "Sur · Botas", "Sur · Urbanas"]
    assert re.findall(r'<p class="group-card__count">([^<]+)</p>', html) == ["1 producto", "2 productos", "1 producto"]
    assert f'href="{link.public_path}?ver=todo"' in html
    assert f'href="{html_lib.escape(_href(link.public_path, "Sur", "Botas"))}"' in html
    assert _names(html) == []
    assert "price__" not in html
    assert "back-link" not in html


def test_group_view_shows_only_that_group_with_a_way_back(client, link):
    html = _get(client, _href(link.public_path, "Sur", "Botas"))

    # Available first, then unavailable (FR-502).
    assert _names(html) == ["Bota 2", "Bota 1"]
    assert "Sur · Botas</h1>" in html
    assert "$ 900,00" in html
    assert f'class="back-link" href="{link.public_path}"' in html


def test_group_without_line_is_reachable(client, link):
    assert _names(_get(client, _href(link.public_path, "Álamo", ""))) == ["Suelta"]


def test_view_all_has_one_heading_per_group(client, link):
    html = _get(client, f"{link.public_path}?ver=todo")

    assert _headings(html) == ["Álamo", "Sur · Botas", "Sur · Urbanas"]
    assert _names(html) == ["Suelta", "Bota 2", "Bota 1", "Urbana 1"]
    sections = html.split('<section class="group"')[1:]
    assert [_names(section) for section in sections] == [["Suelta"], ["Bota 2", "Bota 1"], ["Urbana 1"]]
    assert 'class="back-link"' in html


@pytest.mark.parametrize(
    "query",
    ["", "?ver=todo", "?marca=Sur&linea=Urbanas", "?marca=Otra&linea=Nada", "?ver=%00&marca="],
)
def test_single_group_shows_products_directly(client, make_product, make_link, query, make_factory):
    link = make_link(
        items=[
            (make_product(name=name, factory=make_factory("Sur"), category="Urbanas"), "0") for name in ("Uno", "Dos")
        ]
    )
    html = _get(client, link.public_path + query)

    assert _names(html) == ["Uno", "Dos"]
    assert _group_titles(html) == []
    assert _headings(html) == []
    assert "back-link" not in html


@pytest.mark.parametrize(
    "query",
    [
        "?marca=Otra&linea=Nada",
        "?marca=Sur",
        "?linea=Botas",
        "?marca=Sur&linea=botas",
        "?ver=nada",
        "?marca=%FF&linea=%00",
        "?marca=%3Cscript%3E",
    ],
)
def test_unknown_group_values_show_the_cards(client, link, query):
    html = _get(client, link.public_path + query)
    assert len(_group_titles(html)) == 3
    assert html.count("<script") == 2  # only the two theme scripts, nothing from the query


def test_surrounding_spaces_do_not_split_a_group(client, make_product, make_link, make_factory):
    link = make_link(
        items=[
            (make_product(name="Uno", factory=make_factory("Sur"), category="Botas"), "0"),
            (make_product(name="Dos", factory=make_factory("Sur "), category=" Botas"), "0"),
        ]
    )
    assert _names(_get(client, link.public_path)) == ["Uno", "Dos"]


def test_special_characters_in_names_survive_the_link(client, make_product, make_link, make_factory):
    link = make_link(
        items=[
            (make_product(name="Uno", factory=make_factory("A&B"), category="Niño + #1"), "0"),
            (make_product(name="Dos", factory=make_factory("Sur")), "0"),
        ]
    )
    cards = _get(client, link.public_path)
    hrefs = [html_lib.unescape(h) for h in re.findall(r'<a class="group-card[^"]*" href="([^"]+)"', cards)]
    assert [_names(_get(client, href)) for href in hrefs] == [["Uno"], ["Dos"]]


def test_group_with_nothing_available_goes_last_and_is_labeled(client, make_product, make_link, make_factory):
    link = make_link(
        items=[
            (make_product(name="Vieja", factory=make_factory("Alfa"), status=Product.Status.DELETED), "0"),
            (make_product(name="Nueva", factory=make_factory("Beta")), "0"),
        ]
    )
    html = _get(client, link.public_path)
    assert _group_titles(html) == ["Beta", "Alfa"]
    assert html.count("No disponible") == 1


def test_group_cover_prefers_an_available_product(
    client, make_product, make_link, make_image_file, tmp_media, make_factory
):
    paused = make_product(name="Pausada", factory=make_factory("Sur"), category="Botas", status=Product.Status.PAUSED)
    active = make_product(name="Activa", factory=make_factory("Sur"), category="Botas")
    old = ProductImage.objects.create(product=paused, original=make_image_file(color=(1, 2, 3)))
    cover = ProductImage.objects.create(product=active, original=make_image_file(color=(200, 100, 0)))
    link = make_link(
        items=[(paused, "0"), (active, "0"), (make_product(name="Otra", factory=make_factory("Zeta")), "0")]
    )

    html = _get(client, link.public_path)

    assert cover.rendition_480_filename in html
    assert old.rendition_480_filename not in html
    # WhatsApp preview still describes the whole link.
    assert '<meta property="og:description" content="3 productos">' in html
    assert cover.rendition_1200_filename in html


@pytest.mark.parametrize("query", ["?ver=todo", "?marca=Sur&linea=Botas"])
def test_every_mode_sends_private_headers_and_allows_head(client, link, query):
    for response in (client.get(link.public_path + query), client.head(link.public_path + query)):
        assert response.status_code == 200
        assert response["Cache-Control"] == "no-store"
        assert response["X-Robots-Tag"] == "noindex, nofollow"
        assert response["Referrer-Policy"] == "no-referrer"
    assert client.post(link.public_path + query).status_code == 405


@pytest.mark.parametrize("query", ["", "?ver=todo", "?marca=Marca&linea=L%C3%ADnea+0"])
def test_large_link_uses_a_constant_number_of_queries(client, make_product, make_link, query, make_factory):
    def count(size: int) -> int:
        items = [(make_product(factory=make_factory("Marca"), category=f"Línea {n % 8}"), "5") for n in range(size)]
        link = make_link(items=items)
        with CaptureQueriesContext(connection) as queries:
            _get(client, link.public_path + query)
        return len(queries)

    assert count(400) == count(16) <= 3


def test_html_is_compressed_when_accepted(client, link):
    response = client.get(f"{link.public_path}?ver=todo", HTTP_ACCEPT_ENCODING="gzip")
    assert response["Content-Encoding"] == "gzip"
    assert "Bota 2" in gzip.decompress(response.content).decode()
    assert response["Cache-Control"] == "no-store"
