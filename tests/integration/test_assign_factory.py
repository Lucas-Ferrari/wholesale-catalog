""" "Asignar fábrica" changelist action (US3 scenarios 5–6; FR-211; contracts/admin.md;
research.md §9: the confirmation form contract).
"""

from datetime import timedelta
from decimal import Decimal
from urllib.parse import urlencode

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse
from django.utils import timezone

from catalog.models import Product, ProductImage
from links.models import LinkItem
from tests.integration.html_forms import parse_form

pytestmark = pytest.mark.django_db

CHANGELIST = reverse("admin:catalog_product_changelist")
ACTION = "assign_factory"


def _start(admin_client, products, query: str = "", **extra):
    """The changelist POST that runs the action (what the actions bar sends)."""
    data = {"action": ACTION, "index": "0", "_selected_action": [p.pk for p in products], **extra}
    return admin_client.post(f"{CHANGELIST}{query}", data)


def _confirm_form(response):
    return parse_form(response.content.decode(), attr=("data-assign-factory", "confirm"))


def _confirm(admin_client, response, factory=None):
    """Submit the intermediate page's form like the browser would (choosing `factory`)."""
    form = _confirm_form(response)
    data = form.data
    data["factory"] = [str(factory.pk)] if factory else [""]
    return admin_client.post(form.attrs["action"], data, follow=True)


def _messages(response) -> list[str]:
    return [str(message) for message in get_messages(response.wsgi_request)]


@pytest.fixture
def factories(make_factory):
    return make_factory("Calzados Sur"), make_factory("Pampa")


def test_first_post_renders_the_intermediate_page(admin_client, factories, make_product):
    sur, pampa = factories
    products = [make_product(name=f"Modelo {i}", factory=sur) for i in range(3)]

    response = _start(admin_client, products)

    assert response.status_code == 200
    assert response.templates[0].name == "admin/catalog/product/assign_factory.html"
    html = response.content.decode()
    assert "Asignar fábrica" in html
    assert "Vas a asignar 3 producto(s) a una fábrica." in html
    for product in products:
        assert product.name in html
    assert "Calzados Sur" in html  # current factory shown
    assert "Cancelar" in html and "Asignar" in html
    assert Product.objects.filter(factory=pampa).count() == 0


def test_confirmation_form_contract(admin_client, factories, make_product):
    sur, _ = factories
    products = [make_product(name=f"Modelo {i}", factory=sur) for i in range(2)]
    query = "?" + urlencode({"q": "Modelo", "estado": "active"})

    form = _confirm_form(_start(admin_client, products, query))

    assert form.attrs.get("method", "").lower() == "post"
    assert form.attrs["action"] == f"{CHANGELIST}{query}"
    assert form.data["action"] == [ACTION]
    assert form.data["post"] == ["yes"]
    assert sorted(form.data["_selected_action"]) == sorted(str(p.pk) for p in products)
    assert "index" not in form.data
    assert "select_across" not in form.data or form.data["select_across"] == ["0"]


def test_confirm_moves_all_selected_and_reports_counts(
    admin_client, factories, make_product, make_link, make_image_file, tmp_media
):
    sur, pampa = factories
    moving = [make_product(name=f"Modelo {i}", factory=sur, base_price="1500.00") for i in range(3)]
    already = make_product(name="Ya en Pampa", factory=pampa)
    paused = make_product(name="Pausado", factory=sur, status=Product.Status.PAUSED)
    deleted = make_product(name="Borrado", factory=sur, status=Product.Status.DELETED)
    untouched = make_product(name="No elegido", factory=sur)
    link = make_link(items=[(moving[0], "15")])
    image = ProductImage.objects.create(product=moving[1], original=make_image_file(), position=0)
    Product.objects.update(updated_at=timezone.now() - timedelta(days=3))
    before = timezone.now() - timedelta(minutes=1)

    selected = [*moving, already, paused]
    page = _start(admin_client, selected)
    response = _confirm(admin_client, page, pampa)
    # Deleted products are reachable through the "Eliminados" filter.
    deleted_page = _start(admin_client, [deleted], "?estado=deleted")
    _confirm(admin_client, deleted_page, pampa)

    assert response.redirect_chain[-1][0].startswith(CHANGELIST)
    messages = _messages(response)
    assert "4 producto(s) asignado(s) a «Pampa»." in messages
    assert "1 producto(s) ya estaban en esa fábrica." in messages

    for product in [*moving, already, paused, deleted]:
        product.refresh_from_db()
        assert product.factory == pampa
    for product in moving:
        assert product.base_price == Decimal("1500.00")
        assert product.status == Product.Status.ACTIVE
        assert product.updated_at >= before
    paused.refresh_from_db()
    deleted.refresh_from_db()
    assert paused.status == Product.Status.PAUSED
    assert deleted.status == Product.Status.DELETED
    already.refresh_from_db()
    assert already.updated_at < before  # rows already there aren't rewritten
    untouched.refresh_from_db()
    assert untouched.factory == sur
    assert list(LinkItem.objects.filter(link=link).values_list("product_id", "discount_pct")) == [
        (moving[0].pk, Decimal("15.00"))
    ]
    assert ProductImage.objects.get(pk=image.pk).product_id == moving[1].pk


def test_no_factory_chosen_shows_the_error_and_changes_nothing(admin_client, factories, make_product):
    sur, _ = factories
    products = [make_product(name=f"Modelo {i}", factory=sur) for i in range(2)]

    response = _confirm(admin_client, _start(admin_client, products), factory=None)

    assert response.status_code == 200
    assert response.templates[0].name == "admin/catalog/product/assign_factory.html"
    assert "Este campo es obligatorio." in response.content.decode()
    assert Product.objects.filter(factory=sur).count() == 2
    form = _confirm_form(response)  # same selection still on the page
    assert sorted(form.data["_selected_action"]) == sorted(str(p.pk) for p in products)


def test_cancel_link_goes_back_with_filters_and_changes_nothing(admin_client, factories, make_product):
    sur, pampa = factories
    products = [make_product(name=f"Modelo {i}", factory=sur) for i in range(2)]
    query = "?" + urlencode({"estado": "active", "q": "Modelo"})

    html = _start(admin_client, products, query).content.decode()
    cancel = html.split('data-assign-factory="cancel"', 1)[0].rsplit("<a ", 1)[1]
    href = cancel.split('href="', 1)[1].split('"', 1)[0].replace("&amp;", "&")

    assert href == f"{CHANGELIST}{query}"
    assert admin_client.get(href).status_code == 200
    assert Product.objects.filter(factory=pampa).count() == 0


def test_select_across_moves_exactly_the_filtered_products(admin_client, factories, make_product):
    sur, pampa = factories
    filtered = [make_product(name=f"Sur {i}", factory=sur) for i in range(4)]
    other = make_product(name="Otro", factory=pampa)
    query = "?" + urlencode({"factory__id__exact": sur.pk})

    # "Select all 4": the page posts its visible ids plus select_across=1.
    page = _start(admin_client, filtered[:1], query, select_across="1")
    form = _confirm_form(page)
    assert form.data["select_across"] == ["1"]
    assert len(form.data["_selected_action"]) >= 1
    assert "Vas a asignar 4 producto(s) a una fábrica." in page.content.decode()

    response = _confirm(admin_client, page, pampa)

    assert "4 producto(s) asignado(s) a «Pampa»." in _messages(response)
    assert Product.objects.filter(factory=pampa).count() == 5
    other.refresh_from_db()
    assert other.factory == pampa  # it already was; nothing else touched


def test_select_across_without_any_selected_id_changes_nothing(admin_client, factories, make_product):
    """Why the template always sends ids: Django skips a confirmation POST with none."""
    sur, pampa = factories
    products = [make_product(name=f"Sur {i}", factory=sur) for i in range(3)]
    query = "?" + urlencode({"factory__id__exact": sur.pk})

    data = {"action": ACTION, "post": "yes", "select_across": "1", "factory": str(pampa.pk)}
    response = admin_client.post(f"{CHANGELIST}{query}", data, follow=True)

    assert response.status_code == 200
    assert Product.objects.filter(factory=sur).count() == len(products)
    assert not any("asignado" in message for message in _messages(response))


def test_confirm_with_nothing_left_in_the_selection_warns(admin_client, factories, make_product):
    """The selection can empty out between the two POSTs (e.g. another admin moved the product
    out of the filtered list): say so instead of showing no message at all."""
    sur, pampa = factories
    product = make_product(name="Sur 1", factory=sur)
    query = "?" + urlencode({"factory__id__exact": sur.pk})
    page = _start(admin_client, [product], query)
    Product.objects.filter(pk=product.pk).update(factory=pampa)  # no longer matches the filter

    response = _confirm(admin_client, page, sur)

    assert _messages(response) == ["No había productos seleccionados."]
    product.refresh_from_db()
    assert product.factory == pampa
