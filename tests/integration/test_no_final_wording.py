"""The list price is the base price: no screen may say "final" (specs/007)."""

import re

import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


def _visible(html: str) -> str:
    """Text and user-facing attributes, without tags, class names, scripts or styles."""
    html = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S)
    attributes = re.findall(r'\b(?:alt|title|aria-label|placeholder|content|value)="([^"]*)"', html)
    return " ".join([re.sub(r"<[^>]+>", " ", html), *attributes]).lower()


@pytest.fixture
def data(make_product, make_link, make_image_file, tmp_media):
    product = make_product(colors="Negro", category="Botas")
    product.images.create(original=make_image_file())
    return product, make_link(items=[(product, "10"), (make_product(name="Otra"), "0")])


@pytest.mark.parametrize("query", ["", "?ver=todo"])
def test_public_pages(client, data, query):
    assert not re.search(r"\bfinal", _visible(client.get(data[1].public_path + query).content.decode()))


def test_admin_screens(admin_client, data):
    product, link = data
    urls = [
        reverse("admin:catalog_product_changelist"),
        reverse("admin:catalog_product_change", args=[product.pk]),
        reverse("admin:catalog_factory_change", args=[product.factory_id]),
        reverse("admin:links_clientlink_change", args=[link.pk]),
    ]
    pages = [admin_client.get(url) for url in urls]
    for action in ("assign_factory", "create_link"):
        start = {"action": action, "index": "0", "_selected_action": [product.pk]}
        pages.append(admin_client.post(urls[0], start))
    for page in pages:
        assert page.status_code == 200
        assert not re.search(r"\bfinal", _visible(page.content.decode()))
