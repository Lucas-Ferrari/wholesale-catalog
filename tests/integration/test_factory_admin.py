"""Factories admin (US1; contracts/admin.md § Factories; FR-201, FR-205, FR-206)."""

import json
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from catalog.models import Factory, Product
from tests.integration.html_forms import parse_form

pytestmark = pytest.mark.django_db

CHANGELIST = reverse("admin:catalog_factory_changelist")
ADD = reverse("admin:catalog_factory_add")
DUPLICATE = "Ya existe una fábrica con ese nombre."


def _delete_url(factory: Factory) -> str:
    return reverse("admin:catalog_factory_delete", args=[factory.pk])


def _form_data(**overrides):
    # The products inline's management form is part of every factory form POST (US3).
    data = {
        "name": "Calzados Sur",
        "contact": "",
        "notes": "",
        "products-TOTAL_FORMS": "0",
        "products-INITIAL_FORMS": "0",
        "products-MIN_NUM_FORMS": "0",
        "products-MAX_NUM_FORMS": "1000",
    }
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


def test_protected_delete_drops_only_the_product_permission_note(rf, django_user_model, make_factory, make_product):
    """Only the "producto" entry is noise (products are never deletable); others still show."""
    from django.contrib import admin
    from django.contrib.messages.storage.fallback import FallbackStorage

    factory = make_factory("Calzados Sur")
    make_product(factory=factory)
    staff = django_user_model.objects.create_user("sin-permisos", password="x", is_staff=True)
    request = rf.post(_delete_url(factory))
    request.user = staff
    request.session = {}
    request._messages = FallbackStorage(request)

    model_admin = admin.site._registry[Factory]
    _, _, perms_needed, protected = model_admin.get_deleted_objects([factory], request)

    assert protected
    assert "producto" not in perms_needed
    assert "fábrica" in perms_needed  # this user can't delete factories: Django must still say so


# --- Products inline (US3; contracts/admin.md § Products inline; research.md §8) -----------

PREFIX = "products"
ROW_FIELDS = ["name", "base_price", "sku", "size_curve", "colors"]


def _change_url(factory: Factory, **query) -> str:
    url = reverse("admin:catalog_factory_change", args=[factory.pk])
    return f"{url}?{'&'.join(f'{k}={v}' for k, v in query.items())}" if query else url


def _page_form(admin_client, url: str) -> tuple[str, dict[str, list[str]], int]:
    html = admin_client.get(url).content.decode()
    form = parse_form(html, "factory_form")
    return html, form.data, form.field_count


def _fill_rows(data: dict[str, list[str]], rows: list[dict[str, str]]) -> dict[str, list[str]]:
    """Put `rows` into the empty extra rows, adding rows as the "add another" button would."""
    data = {key: list(values) for key, values in data.items()}
    initial = int(data[f"{PREFIX}-INITIAL_FORMS"][0])
    total = max(int(data[f"{PREFIX}-TOTAL_FORMS"][0]), initial + len(rows))
    data[f"{PREFIX}-TOTAL_FORMS"] = [str(total)]
    for offset, row in enumerate(rows):
        index = initial + offset
        for field in ROW_FIELDS:
            data[f"{PREFIX}-{index}-{field}"] = [row.get(field, "")]
        data.setdefault(f"{PREFIX}-{index}-id", [""])
        data.setdefault(f"{PREFIX}-{index}-factory", data.get(f"{PREFIX}-0-factory", [""]))
    return data


def _inline(response):
    (formset,) = [f for f in response.context["inline_admin_formsets"] if f.formset.prefix == PREFIX]
    return formset


def test_inline_creates_ten_products_in_one_save(admin_client, make_factory):
    factory = make_factory("Calzados Sur")
    _, data, _ = _page_form(admin_client, _change_url(factory))
    rows = [
        {
            "name": f"Modelo {i}",
            "base_price": f"{1000 + i}.50",
            "sku": f"M-{i}",
            "size_curve": "35-40",
            "colors": "Negro",
        }
        for i in range(10)
    ]
    response = admin_client.post(_change_url(factory), _fill_rows(data, rows))
    assert response.status_code == 302, _inline(response).formset.errors

    products = Product.objects.order_by("name")
    assert products.count() == 10
    for product in products:
        assert product.factory == factory
        assert product.status == Product.Status.ACTIVE
        assert product.currency == "ARS"
        assert not product.images.exists()
    first = products.get(name="Modelo 0")
    assert (str(first.base_price), first.sku, first.size_curve, first.colors) == ("1000.50", "M-0", "35-40", "Negro")


@pytest.mark.parametrize(
    ("bad_price", "error"), [("0", "El precio debe ser mayor a 0."), ("", "Este campo es obligatorio.")]
)
def test_one_invalid_row_saves_nothing_and_keeps_typed_rows(admin_client, make_factory, bad_price, error):
    factory = make_factory("Calzados Sur")
    _, data, _ = _page_form(admin_client, _change_url(factory))
    rows = [{"name": "Bota Válida", "base_price": "15000"}, {"name": "Bota Mala", "base_price": bad_price}]
    data = _fill_rows(data, rows)
    data["contact"] = ["11 4444-1234"]  # a factory change in the same save is rolled back too

    response = admin_client.post(_change_url(factory), data)

    assert response.status_code == 200
    assert not Product.objects.exists()
    factory.refresh_from_db()
    assert factory.contact == ""
    formset = _inline(response).formset
    assert formset.errors[0] == {}
    assert formset.errors[1]["base_price"] == [error]
    html = response.content.decode()
    assert 'value="Bota Válida"' in html and 'value="Bota Mala"' in html
    assert error in html


def test_inline_lists_non_deleted_products_and_three_empty_rows(admin_client, make_factory, make_product):
    factory = make_factory("Calzados Sur")
    active = make_product(name="Activa", factory=factory)
    paused = make_product(name="Pausada", factory=factory, status=Product.Status.PAUSED)
    make_product(name="Eliminada", factory=factory, status=Product.Status.DELETED)
    make_product(name="De otra", factory=make_factory("Pampa"))

    response = admin_client.get(_change_url(factory))
    formset = _inline(response).formset
    assert [form.instance for form in formset.initial_forms] == [active, paused]
    assert len(formset.extra_forms) == 3

    html = response.content.decode()
    assert "Productos de esta fábrica" in html
    assert "Eliminada" not in html
    assert "Pausado" in html  # read-only status label
    for product in (active, paused):
        assert reverse("admin:catalog_product_change", args=[product.pk]) in html
    assert f'name="{PREFIX}-0-DELETE"' not in html


def test_inline_add_row_text_is_spanish(admin_client, make_factory):
    response = admin_client.get(_change_url(make_factory("Calzados Sur")))
    html = response.content.decode()
    raw = html.split("data-inline-formset=", 1)[1].split('"', 2)[1]
    options = json.loads(raw.replace("&quot;", '"'))
    assert options["options"]["prefix"] == PREFIX
    # Django capitalizes the verbose name here (helpers.InlineAdminFormSet.inline_formset_data).
    assert options["options"]["addText"] == "Agregar otro/a Producto"


def test_inline_is_paginated_and_a_save_stays_under_the_field_limit(admin_client, make_factory, make_product, settings):
    factory = make_factory("Calzados Sur")
    for index in range(120):
        make_product(name=f"Modelo {index:03d}", factory=factory)

    html, data, field_count = _page_form(admin_client, _change_url(factory))
    assert int(data[f"{PREFIX}-INITIAL_FORMS"][0]) == 50
    assert int(data[f"{PREFIX}-TOTAL_FORMS"][0]) == 53
    assert field_count < settings.DATA_UPLOAD_MAX_NUMBER_FIELDS

    # Saving page 1 with one new row works and doesn't touch the other pages.
    data = _fill_rows(data, [{"name": "Nuevo", "base_price": "100"}])
    data[f"{PREFIX}-0-base_price"] = ["999.99"]
    response = admin_client.post(_change_url(factory), data)
    assert response.status_code == 302, _inline(response).formset.errors
    assert Product.objects.filter(factory=factory).count() == 121
    assert Product.objects.get(name="Modelo 000").base_price == Decimal("999.99")

    # Page 3 shows the remaining products (and the same 3 empty rows).
    page3 = admin_client.get(_change_url(factory, **{f"{PREFIX}-page": 3}))
    formset = _inline(page3).formset
    assert [form.instance.name for form in formset.initial_forms][-1] == "Nuevo"  # "Modelo …" < "Nuevo"
    assert len(formset.initial_forms) == 21
    assert len(formset.extra_forms) == 3


def _factory_page_queries(admin_client, url: str) -> int:
    admin_client.get(url)  # warm up session/caches
    with CaptureQueriesContext(connection) as queries:
        assert admin_client.get(url).status_code == 200
    return len(queries)


def test_factory_page_query_count_does_not_grow_with_rows(admin_client, make_factory, make_product):
    factory = make_factory("Calzados Sur")
    make_product(name="Primero", factory=factory)
    few = _factory_page_queries(admin_client, _change_url(factory))
    for index in range(10):
        make_product(name=f"Modelo {index}", factory=factory)
    assert _factory_page_queries(admin_client, _change_url(factory)) == few
