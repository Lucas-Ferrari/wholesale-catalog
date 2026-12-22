"""US1 scenarios 3–7, contracts/admin.md § Products, data-model.md § Product status lifecycle."""

from decimal import Decimal

import pytest
from django.contrib.admin.widgets import AutocompleteSelect, RelatedFieldWidgetWrapper
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from catalog.models import Factory, Product, ProductImage, factory_key
from tests.integration.html_forms import parse_form

pytestmark = pytest.mark.django_db

CHANGELIST = reverse("admin:catalog_product_changelist")
ADD = reverse("admin:catalog_product_add")


def _default_factory() -> Factory:
    # Same default factory that the make_product fixture uses.
    factory, _ = Factory.objects.get_or_create(name_key=factory_key("Fábrica Sur"), defaults={"name": "Fábrica Sur"})
    return factory


def _form_data(**overrides):
    data = {
        "name": "Zapatilla Runner",
        "factory": str(_default_factory().pk),
        "base_price": "48237.50",
        "currency": "ARS",
        "status": "active",
        "sku": "",
        "size_curve": "",
        "min_bundle_qty": "",
        "colors": "",
        "category": "",
        "description": "",
        "images-TOTAL_FORMS": "0",
        "images-INITIAL_FORMS": "0",
        "images-MIN_NUM_FORMS": "0",
        "images-MAX_NUM_FORMS": "5",
    }
    data.update(overrides)
    return data


def _run_action(admin_client, action, products, **params):
    data = {"action": action, "_selected_action": [p.pk for p in products]}
    return admin_client.post(f"{CHANGELIST}?{'&'.join(f'{k}={v}' for k, v in params.items())}", data)


def test_create_with_required_fields_only_is_active(admin_client):
    response = admin_client.post(ADD, _form_data())
    assert response.status_code == 302, response.context and response.context["adminform"].form.errors
    product = Product.objects.get()
    assert product.status == Product.Status.ACTIVE
    assert product.base_price == Decimal("48237.50")
    assert product.currency == "ARS"


def test_editing_the_base_price_persists(admin_client, make_product):
    product = make_product()
    url = reverse("admin:catalog_product_change", args=[product.pk])
    response = admin_client.post(url, _form_data(base_price="50000.00"))
    assert response.status_code == 302
    product.refresh_from_db()
    assert product.base_price == Decimal("50000.00")


def test_pause_reactivate_delete_restore_actions(admin_client, make_product):
    product = make_product()

    _run_action(admin_client, "pause_products", [product])
    product.refresh_from_db()
    assert product.status == Product.Status.PAUSED

    _run_action(admin_client, "reactivate_products", [product])
    product.refresh_from_db()
    assert product.status == Product.Status.ACTIVE

    _run_action(admin_client, "soft_delete_products", [product])
    product.refresh_from_db()
    assert product.status == Product.Status.DELETED

    _run_action(admin_client, "restore_products", [product], estado="deleted")
    product.refresh_from_db()
    assert product.status == Product.Status.PAUSED  # restore never makes it available by itself


def test_reactivate_does_not_apply_to_deleted_products(admin_client, make_product):
    product = make_product(status=Product.Status.DELETED)
    _run_action(admin_client, "reactivate_products", [product], estado="deleted")
    product.refresh_from_db()
    assert product.status == Product.Status.DELETED


def test_form_rejects_deleted_to_active(admin_client, make_product):
    product = make_product(status=Product.Status.DELETED)
    url = reverse("admin:catalog_product_change", args=[product.pk])
    response = admin_client.post(url, _form_data(status="active"))
    assert response.status_code == 200
    assert "status" in response.context["adminform"].form.errors
    product.refresh_from_db()
    assert product.status == Product.Status.DELETED


def test_default_list_hides_deleted_and_filter_shows_them(admin_client, make_product):
    visible = make_product(name="Visible")
    deleted = make_product(name="Borrado", status=Product.Status.DELETED)

    default = admin_client.get(CHANGELIST)
    shown = list(default.context["cl"].queryset)
    assert visible in shown and deleted not in shown

    filtered = admin_client.get(CHANGELIST, {"estado": "deleted"})
    assert list(filtered.context["cl"].queryset) == [deleted]


def test_products_can_never_be_physically_deleted(admin_client, make_product):
    product = make_product()
    response = admin_client.get(CHANGELIST)
    assert "delete_selected" not in dict(response.context["action_form"].fields["action"].choices)
    delete_url = reverse("admin:catalog_product_delete", args=[product.pk])
    assert admin_client.post(delete_url, {"post": "yes"}).status_code == 403
    assert Product.objects.filter(pk=product.pk).exists()


def test_invalid_image_keeps_the_rest_of_the_form(admin_client, make_oversized_file, tmp_media):
    data = _form_data(name="Bota Texana", **{"images-TOTAL_FORMS": "1", "images-0-position": "0"})
    data["images-0-original"] = make_oversized_file()
    response = admin_client.post(ADD, data)
    assert response.status_code == 200  # form re-displayed with errors, nothing saved
    assert not Product.objects.exists()
    assert not ProductImage.objects.exists()
    form = response.context["adminform"].form
    assert form["name"].value() == "Bota Texana"
    inline_errors = response.context["inline_admin_formsets"][0].formset.errors
    assert any("original" in errors for errors in inline_errors)


def test_valid_image_upload_creates_renditions(admin_client, make_image_file, tmp_media):
    data = _form_data(**{"images-TOTAL_FORMS": "1", "images-0-position": "0"})
    data["images-0-original"] = make_image_file()
    response = admin_client.post(ADD, data)
    assert response.status_code == 302
    image = ProductImage.objects.get()
    assert image.rendition_480.endswith("-480.webp")
    assert image.rendition_1200.endswith("-1200.webp")


# --- Factory on the product form and list (US1; contracts/admin.md § Products) --------------


def test_product_without_factory_is_rejected(admin_client):
    response = admin_client.post(ADD, _form_data(factory=""))
    assert response.status_code == 200
    assert response.context["adminform"].form.errors["factory"] == ["Este campo es obligatorio."]
    assert not Product.objects.exists()


def test_factory_field_is_an_autocomplete_with_add_link(admin_client):
    response = admin_client.get(ADD)
    widget = response.context["adminform"].form.fields["factory"].widget
    assert isinstance(widget, RelatedFieldWidgetWrapper)
    assert isinstance(widget.widget, AutocompleteSelect)
    assert widget.can_add_related
    html = response.content.decode()
    assert 'id="add_id_factory"' in html
    assert reverse("admin:catalog_factory_add") in html


def test_changelist_shows_the_factory_column(admin_client, make_factory, make_product):
    make_product(name="Runner Pro", factory=make_factory("Calzados Sur"))
    html = admin_client.get(CHANGELIST).content.decode()
    assert "Runner Pro" in html
    assert "Calzados Sur" in html


def test_changelist_filters_by_factory(admin_client, make_factory, make_product):
    pampa = make_factory("Pampa")
    mine = make_product(name="Bota", factory=pampa)
    make_product(name="Otra", factory=make_factory("Calzados Sur"))
    response = admin_client.get(CHANGELIST, {"factory__id__exact": pampa.pk})
    assert list(response.context["cl"].queryset) == [mine]


def test_factory_filter_dropdown_is_inside_a_submittable_form(admin_client, make_factory, make_product):
    """Unfold dropdown filters only apply through its filter form (`list_filter_submit`)."""
    make_product(factory=make_factory("Pampa"))
    make_product(factory=make_factory("Calzados Sur"))  # a related filter needs ≥ 2 choices to show
    html = admin_client.get(CHANGELIST).content.decode()
    form = html.split('<form id="filter-form" method="get"', 1)
    assert len(form) == 2, "filter panel is not a form: the factory dropdown can't be applied"
    assert 'name="factory__id__exact"' in form[1].split("</form>", 1)[0]


def test_changelist_search_matches_factory_name(admin_client, make_factory, make_product):
    mine = make_product(name="Bota", factory=make_factory("Pampa"))
    make_product(name="Otra", factory=make_factory("Calzados Sur"))
    response = admin_client.get(CHANGELIST, {"q": "pampa"})
    assert list(response.context["cl"].queryset) == [mine]


def test_changelist_sorts_by_factory_case_insensitively(admin_client, make_factory, make_product):
    for name in ["Zeta", "pampa", "Alfa"]:
        make_product(name=f"Modelo {name}", factory=make_factory(name))
    model_admin = admin_client.get(CHANGELIST).context["cl"].model_admin
    column = model_admin.list_display.index("factory_column") + 1

    ascending = admin_client.get(CHANGELIST, {"o": str(column)}).context["cl"].result_list
    assert [p.factory.name for p in ascending] == ["Alfa", "pampa", "Zeta"]
    descending = admin_client.get(CHANGELIST, {"o": f"-{column}"}).context["cl"].result_list
    assert [p.factory.name for p in descending] == ["Zeta", "pampa", "Alfa"]


def _changelist_queries(admin_client) -> int:
    admin_client.get(CHANGELIST)  # warm up session/caches
    with CaptureQueriesContext(connection) as queries:
        assert admin_client.get(CHANGELIST).status_code == 200
    return len(queries)


def test_changelist_query_count_does_not_grow_with_rows(admin_client, make_factory, make_product):
    for index in range(2):
        make_product(name=f"Primero {index}", factory=make_factory(f"Fábrica {index}"))
    few = _changelist_queries(admin_client)
    for index in range(2, 8):
        make_product(name=f"Después {index}", factory=make_factory(f"Fábrica {index}"))
    many = _changelist_queries(admin_client)
    assert many == few


# --- Filter form keeps the other active filters (review finding: estado was dropped) -------


def _filter_form(html: str):
    """What the browser submits when the admin presses "Aplicar filtros"."""
    return parse_form(html, "filter-form")


@pytest.mark.parametrize("estado", ["deleted", "paused"])
def test_applying_the_factory_dropdown_keeps_the_status_filter(admin_client, make_factory, make_product, estado):
    pampa, sur = make_factory("Pampa"), make_factory("Calzados Sur")
    wanted = make_product(name="Bota", factory=pampa, status=estado)
    make_product(name="Activa", factory=pampa)
    make_product(name="Otra", factory=sur, status=estado)

    page = admin_client.get(CHANGELIST, {"estado": estado, "q": "o"})
    form = _filter_form(page.content.decode())
    assert form.data.get("estado") == [estado], form.data
    assert form.data.get("q") == ["o"]

    # The admin picks a factory in the dropdown and presses the apply button.
    submitted = {**form.data, "factory__id__exact": [str(pampa.pk)]}
    response = admin_client.get(CHANGELIST, submitted)
    assert list(response.context["cl"].queryset) == [wanted]


def test_applying_the_filter_form_keeps_the_category_filter(admin_client, make_factory, make_product):
    pampa = make_factory("Pampa")
    make_factory("Calzados Sur")
    wanted = make_product(name="Bota", factory=pampa, category="Botas")
    make_product(name="Runner", factory=pampa, category="Zapatillas")
    make_product(name="Otra", factory=make_factory("Calzados Sur"), category="Botas")

    page = admin_client.get(CHANGELIST, {"category": "Botas"})
    assert list(page.context["cl"].queryset) != [wanted]  # both "Botas" products
    form = _filter_form(page.content.decode())
    assert form.data.get("category") == ["Botas"], form.data

    response = admin_client.get(CHANGELIST, {**form.data, "factory__id__exact": [str(pampa.pk)]})
    assert list(response.context["cl"].queryset) == [wanted]


def test_empty_status_parameter_means_without_deleted(admin_client, make_product):
    visible = make_product(name="Visible")
    make_product(name="Borrado", status=Product.Status.DELETED)
    response = admin_client.get(CHANGELIST, {"estado": ""})
    assert list(response.context["cl"].queryset) == [visible]
    assert "estado" not in _filter_form(response.content.decode()).data


def test_default_status_is_not_carried_by_the_filter_form(admin_client, make_factory, make_product):
    make_product(factory=make_factory("Pampa"))
    make_product(factory=make_factory("Calzados Sur"))
    form = _filter_form(admin_client.get(CHANGELIST).content.decode())
    assert "estado" not in form.data


def test_filter_apply_button_is_in_spanish(admin_client, make_factory, make_product):
    make_product(factory=make_factory("Pampa"))
    make_product(factory=make_factory("Calzados Sur"))
    html = admin_client.get(CHANGELIST).content.decode()
    assert "Aplicar filtros" in html  # locale/es_AR: Unfold ships no es-AR catalog
    assert "Apply Filters" not in html
    assert "Filtros" in html and "Filters" not in html
    assert "Escribí para buscar" in html and "Type to search" not in html
    assert "- Elegí una opción -" in html  # actions bar (Django 6 label missing from es_AR)
