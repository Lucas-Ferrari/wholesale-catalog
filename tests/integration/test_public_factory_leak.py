"""No public response reveals factory data (US2; FR-208, SC-204; research.md §7;
contracts/public-routes.md § Factory never exposed).

Test A (content): sentinel name/contact/notes absent from every body and header.
Test B (structure): no public request runs SQL on `catalog_factory`.
"""

import re
from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from catalog.models import Product, ProductImage
from links.ratelimit import FAILURE_LIMIT

pytestmark = pytest.mark.django_db

SENTINELS = ["Fábrica Centinela QX7", "+54 9 11 0000-7777", "nota-secreta-qx7"]
OG_TAG = re.compile(r'<meta property="og:(title|description|url|image)" content="([^"]*)">')


@pytest.fixture
def catalog(make_factory, make_product, make_link, make_image_file, tmp_media, settings):
    settings.SITE_URL = "https://catalogo.example"
    factory = make_factory(SENTINELS[0], contact=SENTINELS[1], notes=SENTINELS[2])
    available = make_product(
        name="Runner Pro",
        factory=factory,
        sku="RP-001",
        size_curve="38-44",
        min_bundle_qty=6,
        colors="Negro, Blanco",
        category="Zapatillas",
        description="Capellada de cuero.",
    )
    cover = ProductImage.objects.create(product=available, original=make_image_file(), position=0)
    paused = make_product(name="Bota Pausada", factory=factory, status=Product.Status.PAUSED)
    items = [(available, "15"), (paused, "0")]
    return {
        "active": make_link(items=items),
        "deactivated": make_link(items=items, is_active=False),
        "expired": make_link(items=items, expires_on=timezone.localdate() - timedelta(days=1)),
        "cover": cover,
        "product": available,
    }


def _get(client, path: str, **extra):
    with CaptureQueriesContext(connection) as queries:
        response = client.get(path, **extra)
    return response, [query["sql"].lower() for query in queries]


def _assert_no_factory_data(response, queries, *, check_body: bool = True):
    leaked = [sql for sql in queries if "catalog_factory" in sql]
    assert not leaked, leaked
    headers = " ".join(f"{name}: {value}" for name, value in response.items()).casefold()
    for sentinel in SENTINELS:
        assert sentinel.casefold() not in headers
    if check_body:
        body = response.content.decode().casefold()
        for sentinel in SENTINELS:
            assert sentinel.casefold() not in body


def test_active_link_page(client, catalog):
    response, queries = _get(client, catalog["active"].public_path)
    assert response.status_code == 200
    _assert_no_factory_data(response, queries)

    html = response.content.decode()
    assert "card__brand" not in html
    assert '<img class="card__image"' in html
    assert re.search(r'alt="([^"]*)"', html.split('<img class="card__image"', 1)[1]).group(1) == "Runner Pro"

    og = dict(OG_TAG.findall(html))
    assert set(og) == {"title", "description", "url", "image"}
    for content in og.values():
        for sentinel in SENTINELS:
            assert sentinel.casefold() not in content.casefold()


def test_non_canonical_url_redirects(client, catalog):
    link = catalog["active"]
    response, queries = _get(client, f"/c/{link.code}/")
    assert response.status_code == 301
    assert response["Location"] == link.public_path
    _assert_no_factory_data(response, queries)


@pytest.mark.parametrize("state", ["deactivated", "expired"])
def test_unavailable_link_pages(client, catalog, state):
    response, queries = _get(client, catalog[state].public_path)
    assert response.status_code == 410
    _assert_no_factory_data(response, queries)


def test_unknown_code(client, catalog):
    response, queries = _get(client, "/c/zzzzzzzz/", REMOTE_ADDR="198.51.100.21")
    assert response.status_code == 404
    _assert_no_factory_data(response, queries)


def test_rate_limited(client, catalog):
    ip = "198.51.100.22"
    for _ in range(FAILURE_LIMIT):
        client.get("/c/zzzzzzzz/", REMOTE_ADDR=ip)
    response, queries = _get(client, "/c/zzzzzzzz/", REMOTE_ADDR=ip)
    assert response.status_code == 429
    _assert_no_factory_data(response, queries)


def test_generic_not_found_path(client, catalog):
    response, queries = _get(client, "/no-existe/")
    assert response.status_code == 404
    _assert_no_factory_data(response, queries)


def test_rendition(client, catalog):
    url = reverse("rendition", args=[catalog["cover"].rendition_480_filename])
    response, queries = _get(client, url)
    assert response.status_code == 200
    _assert_no_factory_data(response, queries, check_body=False)  # binary WebP


def test_healthz(client, catalog):
    response, queries = _get(client, "/healthz")
    assert response.status_code == 200
    _assert_no_factory_data(response, queries)


def test_factory_fixture_is_really_linked(catalog):
    """Guards the tests above: the sentinel factory is the product's factory."""
    assert catalog["product"].factory.name == SENTINELS[0]
    assert catalog["product"].base_price == Decimal("48237.50")


# --- Other methods and outcomes (HEAD, POST → 405, missing rendition → 404) ----------------


def _public_paths(catalog) -> dict[str, tuple[str, int]]:
    link = catalog["active"]
    return {
        "active": (link.public_path, 200),
        "redirect": (f"/c/{link.code}/", 301),
        "deactivated": (catalog["deactivated"].public_path, 410),
        "expired": (catalog["expired"].public_path, 410),
        "rendition": (reverse("rendition", args=[catalog["cover"].rendition_480_filename]), 200),
        "healthz": ("/healthz", 200),
    }


def _request(client, method: str, path: str, **extra):
    with CaptureQueriesContext(connection) as queries:
        response = getattr(client, method)(path, **extra)
    return response, [query["sql"].lower() for query in queries]


@pytest.mark.parametrize("name", ["active", "redirect", "deactivated", "expired", "rendition", "healthz"])
def test_head_requests(client, catalog, name):
    path, status = _public_paths(catalog)[name]
    response, queries = _request(client, "head", path)
    assert response.status_code == status
    _assert_no_factory_data(response, queries, check_body=False)
    body = b"".join(response.streaming_content) if response.streaming else response.content
    assert not body  # HEAD never carries a body


def test_head_unknown_code(client, catalog):
    response, queries = _request(client, "head", "/c/zzzzzzzz/", REMOTE_ADDR="198.51.100.23")
    assert response.status_code == 404
    _assert_no_factory_data(response, queries, check_body=False)


@pytest.mark.parametrize("name", ["active", "redirect", "deactivated", "expired", "rendition", "healthz"])
def test_post_is_refused(csrf_client, catalog, name):
    path, _ = _public_paths(catalog)[name]
    response, queries = _request(csrf_client, "post", path)
    assert response.status_code == 405
    _assert_no_factory_data(response, queries)


def test_missing_rendition(client, catalog):
    missing = "0" * 32 + "-480.webp"
    response, queries = _request(client, "get", reverse("rendition", args=[missing]))
    assert response.status_code == 404
    _assert_no_factory_data(response, queries)
