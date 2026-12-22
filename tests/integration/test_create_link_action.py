""" "Crear link para cliente" changelist action: selected products become a new client link."""

from decimal import Decimal

import pytest
from django.urls import reverse

from catalog.models import Product
from links.models import ClientLink
from tests.integration.html_forms import parse_form

pytestmark = pytest.mark.django_db

CHANGELIST = reverse("admin:catalog_product_changelist")


def _start(admin_client, products):
    data = {"action": "create_link", "index": "0", "_selected_action": [p.pk for p in products]}
    return admin_client.post(CHANGELIST, data)


def _confirm(admin_client, response, **fields):
    form = parse_form(response.content.decode(), attr=("data-create-link", "confirm"))
    data = form.data
    data.update({key: [value] for key, value in fields.items()})
    return admin_client.post(form.attrs["action"], data)


def test_creates_link_with_selected_products_and_skips_deleted(admin_client, make_product):
    a = make_product(name="A")
    b = make_product(name="B", status=Product.Status.PAUSED)
    gone = make_product(name="C", status=Product.Status.DELETED)

    page = _start(admin_client, [a, b, gone])
    assert page.status_code == 200
    assert "Vas a crear un link con 2 producto(s)" in page.content.decode()

    response = _confirm(admin_client, page, client_label="Zapatería Sol", discount_pct="10", expires_on="")

    link = ClientLink.objects.get()
    assert response.status_code == 302
    assert response["Location"] == reverse("admin:links_clientlink_change", args=[link.pk])
    assert link.client_label == "Zapatería Sol"
    items = list(link.items.order_by("position"))
    assert {item.product for item in items} == {a, b}
    assert all(item.discount_pct == Decimal("10") for item in items)


def test_invalid_discount_shows_the_form_again(admin_client, make_product):
    page = _start(admin_client, [make_product()])
    response = _confirm(admin_client, page, client_label="X", discount_pct="80", expires_on="")
    assert response.status_code == 200
    assert not ClientLink.objects.exists()


def test_product_list_offers_list_and_grid_views(admin_client, make_product):
    make_product()
    html = admin_client.get(CHANGELIST).content.decode()
    assert 'data-product-view="list"' in html
    assert 'data-product-view="grid"' in html
