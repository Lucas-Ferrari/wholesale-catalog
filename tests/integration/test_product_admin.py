"""US1 scenarios 3–7, contracts/admin.md § Products, data-model.md § Product status lifecycle."""

from decimal import Decimal

import pytest
from django.urls import reverse

from catalog.models import Factory, Product, ProductImage, factory_key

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
