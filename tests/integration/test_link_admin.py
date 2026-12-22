"""US2 scenarios 1–5, contracts/admin.md § Client links."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from catalog.models import Product
from links.models import ClientLink, LinkItem

pytestmark = pytest.mark.django_db

CHANGELIST = reverse("admin:links_clientlink_changelist")
ADD = reverse("admin:links_clientlink_add")


def _form_data(items, **overrides):
    """items: list of (product, discount, position) tuples."""
    data = {
        "client_label": "Zapatería Núñez",
        "expires_on": "",
        "is_active": "on",
        "items-TOTAL_FORMS": str(len(items)),
        "items-INITIAL_FORMS": "0",
        "items-MIN_NUM_FORMS": "0",
        "items-MAX_NUM_FORMS": "1000",
    }
    for index, (product, discount, position) in enumerate(items):
        data[f"items-{index}-product"] = str(product.pk)
        data[f"items-{index}-discount_pct"] = str(discount)
        data[f"items-{index}-position"] = str(position)
    data.update(overrides)
    return data


def _all_errors(response) -> str:
    """Every error message on the page: main form, inline forms and inline non-form errors."""
    texts: list[str] = []
    for formset in response.context["inline_admin_formsets"]:
        texts.extend(str(error) for error in formset.formset.non_form_errors())
        for form_errors in formset.formset.errors:
            texts.extend(str(message) for messages in form_errors.values() for message in messages)
    texts.extend(str(e) for errors in response.context["adminform"].form.errors.values() for e in errors)
    return " ".join(texts)


@pytest.fixture
def products(make_product):
    return [make_product(name=f"Modelo {n}") for n in range(3)]


def test_creating_a_link_generates_code_and_public_url(admin_client, products, settings):
    settings.SITE_URL = "https://catalogo.example"
    response = admin_client.post(
        ADD, _form_data([(products[0], "15", 0), (products[1], "12.5", 1), (products[2], "0", 2)])
    )
    assert response.status_code == 302, _all_errors(response)
    link = ClientLink.objects.get()
    assert len(link.code) == 8
    assert link.items.count() == 3
    assert link.items.get(product=products[1]).discount_pct == Decimal("12.50")

    change = admin_client.get(reverse("admin:links_clientlink_change", args=[link.pk]))
    assert f"https://catalogo.example/c/zapateria-nunez-{link.code}/" in change.content.decode()


@pytest.mark.parametrize(
    ("discount", "message"),
    [
        ("-0.01", "El descuento debe estar entre 0% y 60%."),
        ("60.01", "El descuento debe estar entre 0% y 60%."),
        ("12.345", "Máximo 2 decimales."),
    ],
)
def test_invalid_discounts_are_rejected(admin_client, products, discount, message):
    response = admin_client.post(ADD, _form_data([(products[0], discount, 0)]))
    assert response.status_code == 200
    assert message in _all_errors(response)
    assert not ClientLink.objects.exists()


@pytest.mark.parametrize("discount", ["0", "60", "12.75"])
def test_boundary_discounts_are_accepted(admin_client, products, discount):
    response = admin_client.post(ADD, _form_data([(products[0], discount, 0)]))
    assert response.status_code == 302, _all_errors(response)
    assert LinkItem.objects.get().discount_pct == Decimal(discount)


def test_same_product_twice_is_rejected(admin_client, products):
    response = admin_client.post(ADD, _form_data([(products[0], "10", 0), (products[0], "20", 1)]))
    assert response.status_code == 200
    assert "Este producto ya está en el link." in _all_errors(response)
    assert not ClientLink.objects.exists()


def test_link_without_products_is_rejected(admin_client):
    response = admin_client.post(ADD, _form_data([]))
    assert response.status_code == 200
    assert "Agregá al menos un producto." in _all_errors(response)


def test_paused_product_can_be_added(admin_client, make_product):
    paused = make_product(status=Product.Status.PAUSED)
    response = admin_client.post(ADD, _form_data([(paused, "0", 0)]))
    assert response.status_code == 302, _all_errors(response)


def test_deleted_product_cannot_be_added(admin_client, make_product):
    deleted = make_product(status=Product.Status.DELETED)
    response = admin_client.post(ADD, _form_data([(deleted, "0", 0)]))
    assert response.status_code == 200
    assert not ClientLink.objects.exists()


def test_existing_item_with_a_product_deleted_later_can_still_be_saved(admin_client, make_product, make_link):
    product = make_product()
    link = make_link(items=[(product, "10")])
    product.status = Product.Status.DELETED
    product.save()
    item = link.items.get()
    data = _form_data([], **{"items-TOTAL_FORMS": "1", "items-INITIAL_FORMS": "1"})
    data.update(
        {
            "items-0-id": str(item.pk),
            "items-0-link": str(link.pk),
            "items-0-product": str(product.pk),
            "items-0-discount_pct": "20",
            "items-0-position": "0",
        }
    )
    response = admin_client.post(reverse("admin:links_clientlink_change", args=[link.pk]), data)
    assert response.status_code == 302, _all_errors(response)
    item.refresh_from_db()
    assert item.discount_pct == Decimal("20")


def test_product_autocomplete_excludes_deleted_products(admin_client, make_product):
    make_product(name="Activo Uno")
    make_product(name="Pausado Dos", status=Product.Status.PAUSED)
    make_product(name="Borrado Tres", status=Product.Status.DELETED)
    response = admin_client.get(
        reverse("admin:autocomplete"),
        {"app_label": "links", "model_name": "linkitem", "field_name": "product", "term": ""},
    )
    assert response.status_code == 200
    names = " ".join(result["text"] for result in response.json()["results"])
    assert "Activo Uno" in names
    assert "Pausado Dos" in names
    assert "Borrado Tres" not in names


def test_deactivate_and_reactivate_actions(admin_client, make_product, make_link):
    link = make_link(items=[(make_product(), "0")])
    admin_client.post(CHANGELIST, {"action": "deactivate_links", "_selected_action": [link.pk]})
    link.refresh_from_db()
    assert link.is_active is False
    admin_client.post(CHANGELIST, {"action": "reactivate_links", "_selected_action": [link.pk]})
    link.refresh_from_db()
    assert link.is_active is True


def test_changelist_shows_state_badges(admin_client, make_product, make_link):
    product = make_product()
    make_link(items=[(product, "0")], client_label="Activo SA")
    make_link(items=[(product, "0")], client_label="Viejo SA", expires_on=timezone.localdate() - timedelta(days=1))
    make_link(items=[(product, "0")], client_label="Apagado SA", is_active=False)
    html = admin_client.get(CHANGELIST).content.decode()
    for label in ("Activo", "Vencido", "Desactivado"):
        assert label in html


def test_state_filter(admin_client, make_product, make_link):
    product = make_product()
    active = make_link(items=[(product, "0")], client_label="A")
    expired = make_link(items=[(product, "0")], client_label="B", expires_on=date(2020, 1, 1))
    off = make_link(items=[(product, "0")], client_label="C", is_active=False)
    for value, expected in (("active", active), ("expired", expired), ("deactivated", off)):
        response = admin_client.get(CHANGELIST, {"estado": value})
        assert list(response.context["cl"].queryset) == [expected]


def test_price_column_is_titled_list_price_to_discounted(admin_client, make_product, make_link):
    """The list price is the base price; what a client pays has other variables, so no "final" wording."""
    link = make_link(items=[(make_product(), "10")])
    html = admin_client.get(reverse("admin:links_clientlink_change", args=[link.pk])).content.decode()
    assert "precio de lista → con descuento" in html.lower()
    assert "→ final" not in html.lower()


# --- Factory in the product picker (US1; FR-207) ---------------------------------------------


def test_product_autocomplete_matches_factory_name(admin_client, make_factory, make_product):
    pampa = make_factory("Pampa")
    make_product(name="Bota", factory=pampa)
    make_product(name="Sandalia", factory=pampa, status=Product.Status.PAUSED)
    make_product(name="Borrada", factory=pampa, status=Product.Status.DELETED)
    make_product(name="Ajena", factory=make_factory("Calzados Sur"))

    response = admin_client.get(
        reverse("admin:autocomplete"),
        {"app_label": "links", "model_name": "linkitem", "field_name": "product", "term": "pampa"},
    )
    assert response.status_code == 200
    labels = sorted(result["text"] for result in response.json()["results"])
    assert labels == ["Bota (Pampa)", "Sandalia (Pampa)"]


def _change_page_queries(admin_client, link) -> int:
    url = reverse("admin:links_clientlink_change", args=[link.pk])
    admin_client.get(url)  # warm up session/caches
    with CaptureQueriesContext(connection) as queries:
        assert admin_client.get(url).status_code == 200
    return len(queries)


def test_link_change_page_query_count_does_not_grow_with_items(admin_client, make_factory, make_product, make_link):
    def link_with(count: int):
        products = [
            make_product(name=f"Modelo {count}-{n}", factory=make_factory(f"Fábrica {count}-{n}")) for n in range(count)
        ]
        return make_link(items=[(product, "0") for product in products])

    assert _change_page_queries(admin_client, link_with(6)) == _change_page_queries(admin_client, link_with(2))
