"""Factories admin (US1; contracts/admin.md § Factories; FR-201, FR-205, FR-206)."""

import json

import pytest
from django.urls import reverse

from catalog.models import Factory, Product

pytestmark = pytest.mark.django_db

CHANGELIST = reverse("admin:catalog_factory_changelist")
ADD = reverse("admin:catalog_factory_add")
DUPLICATE = "Ya existe una fábrica con ese nombre."


def _delete_url(factory: Factory) -> str:
    return reverse("admin:catalog_factory_delete", args=[factory.pk])


def _form_data(**overrides):
    data = {"name": "Calzados Sur", "contact": "", "notes": ""}
    data.update(overrides)
    return data


# --- List -----------------------------------------------------------------------------------


def test_list_shows_name_contact_and_non_deleted_product_count(admin_client, make_factory, make_product):
    factory = make_factory("Calzados Sur", contact="11 4444-1234")
    make_product(factory=factory, status=Product.Status.ACTIVE)
    make_product(factory=factory, status=Product.Status.PAUSED)
    make_product(factory=factory, status=Product.Status.DELETED)

    response = admin_client.get(CHANGELIST)
    html = response.content.decode()
    changelist = response.context["cl"]
    (row,) = changelist.result_list

    assert "Calzados Sur" in html
    assert "11 4444-1234" in html
    assert changelist.model_admin.product_count(row) == 2


def test_list_is_ordered_case_insensitively(admin_client, make_factory):
    for name in ["Zeta", "pampa", "Alfa"]:
        make_factory(name)
    response = admin_client.get(CHANGELIST)
    names = [factory.name for factory in response.context["cl"].result_list]
    assert names == ["Alfa", "pampa", "Zeta"]  # binary order would put "pampa" last


def test_search_by_name(admin_client, make_factory):
    make_factory("Calzados Sur")
    make_factory("Pampa")
    response = admin_client.get(CHANGELIST, {"q": "calzados"})
    assert [factory.name for factory in response.context["cl"].result_list] == ["Calzados Sur"]


# --- Add / change ---------------------------------------------------------------------------


def test_add_form_creates_a_factory(admin_client):
    response = admin_client.post(ADD, _form_data(contact="11 4444-1234", notes="Entrega los martes"))
    assert response.status_code == 302
    factory = Factory.objects.get()
    assert (factory.name, factory.name_key) == ("Calzados Sur", "calzados sur")
    assert factory.contact == "11 4444-1234"
    assert factory.notes == "Entrega los martes"


def test_duplicate_name_ignoring_case_and_spaces_is_rejected_on_the_name_field(admin_client, make_factory):
    make_factory("Calzados Sur")
    response = admin_client.post(ADD, _form_data(name="calzados sur "))
    assert response.status_code == 200
    assert response.context["adminform"].form.errors["name"] == [DUPLICATE]
    assert Factory.objects.count() == 1


def test_editing_a_factory_keeps_its_own_name(admin_client, make_factory):
    factory = make_factory("Calzados Sur")
    url = reverse("admin:catalog_factory_change", args=[factory.pk])
    response = admin_client.post(url, _form_data(contact="11 4444-1234"))
    assert response.status_code == 302
    factory.refresh_from_db()
    assert factory.contact == "11 4444-1234"


def test_popup_add_returns_the_new_factory_to_the_opener(admin_client):
    response = admin_client.post(f"{ADD}?_popup=1", {**_form_data(name="Pampa"), "_popup": "1"})
    assert response.status_code == 200
    factory = Factory.objects.get()
    data = json.loads(response.context["popup_response_data"])
    assert data["value"] == str(factory.pk)
    assert data["obj"] == "Pampa"


# --- Delete (FR-206) ------------------------------------------------------------------------


@pytest.mark.parametrize("status", [Product.Status.ACTIVE, Product.Status.PAUSED, Product.Status.DELETED])
def test_single_delete_of_a_factory_with_products_is_refused_with_a_clear_message(
    admin_client, make_factory, make_product, status
):
    factory = make_factory("Calzados Sur")
    make_product(name="Runner Pro", factory=factory, status=status)

    page = admin_client.get(_delete_url(factory))
    html = page.content.decode()
    assert page.status_code == 200
    assert page.context["protected"]
    assert "Runner Pro" in html
    assert "No se puede eliminar la fábrica «Calzados Sur» porque todavía tiene 1 producto" in html
    assert "no tiene permiso" not in html

    response = admin_client.post(_delete_url(factory), {"post": "yes"})
    assert response.status_code == 200
    assert Factory.objects.filter(pk=factory.pk).exists()


def test_bulk_delete_of_a_factory_with_products_is_refused(admin_client, make_factory, make_product):
    busy = make_factory("Calzados Sur")
    empty = make_factory("Vacía")
    make_product(factory=busy, status=Product.Status.DELETED)
    make_product(factory=busy)

    selection = {"action": "delete_selected", "_selected_action": [busy.pk, empty.pk]}
    page = admin_client.post(CHANGELIST, selection)
    html = page.content.decode()
    assert page.status_code == 200
    assert page.context["protected"]
    assert "No se puede eliminar la fábrica «Calzados Sur» porque todavía tiene 2 productos" in html
    assert "Zapatilla Runner (Calzados Sur)" in html  # the protected products are listed
    assert "no tiene permiso" not in html  # not Django's misleading permission note

    admin_client.post(CHANGELIST, {**selection, "post": "yes"})
    assert set(Factory.objects.values_list("pk", flat=True)) == {busy.pk, empty.pk}


def test_empty_factory_is_deleted(admin_client, make_factory):
    factory = make_factory("Vacía")
    page = admin_client.get(_delete_url(factory))
    assert not page.context["protected"]
    assert "No se puede eliminar" not in page.content.decode()

    response = admin_client.post(_delete_url(factory), {"post": "yes"})
    assert response.status_code == 302
    assert not Factory.objects.exists()
