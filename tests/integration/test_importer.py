"""Upload -> preview -> confirm (spec 006 US1-US3, constitution VI). Synthetic files only."""

from decimal import Decimal

import pytest
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from catalog.models import Product
from importer import service
from importer.models import ImportBatch
from importer.planning import FINAL, LIST
from tests.support.supplier_pdfs import Row, photo_catalog_pdf, price_list_pdf

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("tmp_media")]

LINE = "URBANA HOMBRE"


def price_list(*rows: Row) -> tuple[str, bytes]:
    return "lista.pdf", price_list_pdf([(LINE, rows)])


def run(*uploads, basis=LIST, pause=True):
    batch = service.stage(list(uploads), "Gummi")
    plan = service.plan_for(batch, basis)
    summary = service.apply_batch(batch, basis, pause, plan.fingerprint())
    return plan, summary


def test_staging_writes_no_product():
    service.stage([price_list(Row("QA1"))], "Gummi")
    assert not Product.objects.exists()


def test_one_product_per_code_with_merged_colors_and_photos():
    run(
        price_list(Row("ZAP MH QA1", "NEGRO"), Row("ZAP MH QA1", "AZUL"), Row("ZAP MH QA1", "ROJO", delivery="AGOTADO"))
    )
    product = Product.objects.get()
    assert (product.sku, product.name, product.brand, product.category) == ("ZAP MH QA1", "ZAP MH QA1", "Gummi", LINE)
    assert (product.colors, product.size_curve, product.status) == ("NEGRO, AZUL", "39/45", Product.Status.ACTIVE)
    assert (product.base_price, product.currency) == (Decimal("10000.00"), "ARS")
    assert product.images.count() == 3


def test_final_price_can_be_chosen_as_base_price():
    run(price_list(Row("QA1")), basis=FINAL)
    assert Product.objects.get().base_price == Decimal("8000.00")


def test_reimport_changes_nothing_and_a_new_list_updates_the_price():
    old = price_list(Row("ZAP MH QA1"))
    run(old)
    plan, summary = run(old)
    assert (len(plan.unchanged), summary["new"], summary["updated"]) == (1, 0, 0)

    plan, summary = run(price_list(Row("ZAP QA-1", price="$ 12.000", final="$ 9.600")))
    assert [(i.old_price, i.price) for i in plan.price_changes] == [(Decimal("10000.00"), Decimal("12000.00"))]
    product = Product.objects.get()
    assert (product.base_price, product.sku, product.images.count()) == (Decimal("12000.00"), "ZAP MH QA1", 1)


def test_conflicting_price_is_flagged_and_not_applied(make_product):
    make_product(sku="QA2", brand="Gummi", base_price="500")
    rows = (
        Row("QA1", "NEGRO"),
        Row("QA1", "AZUL", price="$ 11.000", final="$ 8.800"),
        Row("QA2", "NEGRO"),
        Row("QA2", "AZUL", price="$ 11.000", final="$ 8.800"),
    )
    plan, _ = run(price_list(*rows))
    assert [i.code for i in plan.flagged] == ["QA1", "QA2"]
    assert not Product.objects.filter(sku="QA1").exists()
    assert Product.objects.get(sku="QA2").base_price == Decimal("500.00")


def test_conflicting_size_curve_is_flagged_and_left_blank():
    plan, _ = run(price_list(Row("QA1", curve="39/45"), Row("QA1", "AZUL", curve="35/40")))
    assert "Curvas" in plan.flagged[0].flags[0]
    assert Product.objects.get().size_curve == ""


@pytest.mark.parametrize(("pause", "status"), [(True, Product.Status.PAUSED), (False, Product.Status.ACTIVE)])
def test_sold_out_models_are_paused_only_when_confirmed(pause, status):
    run(price_list(Row("QA1", delivery="AGOTADO")), pause=pause)
    assert Product.objects.get().status == status


def test_sold_out_existing_product_is_paused_and_not_reactivated_later():
    run(price_list(Row("QA1")))
    plan, summary = run(price_list(Row("QA1", delivery="AGOTADO")))
    assert (len(plan.to_pause), summary["paused"]) == (1, 1)

    plan, _ = run(price_list(Row("QA1")))
    assert "no se reactiva" in plan.flagged[0].flags[0]
    assert Product.objects.get().status == Product.Status.PAUSED


def test_missing_and_deleted_products_are_only_reported(make_product):
    absent = make_product(sku="QA9", brand="Gummi", category=LINE)
    other_line = make_product(sku="QA8", brand="Gummi", category="OTRA")
    deleted = make_product(sku="QA1", brand="Gummi", status=Product.Status.DELETED, base_price="5")

    plan, _ = run(price_list(Row("QA1"), Row("QA2")))

    assert plan.missing == [absent]
    deleted.refresh_from_db()
    assert (deleted.status, deleted.base_price) == (Product.Status.DELETED, Decimal("5.00"))
    assert Product.objects.filter(sku="QA1").count() == 1
    assert Product.objects.get(pk=other_line.pk).status == Product.Status.ACTIVE


def test_catalog_photos_win_and_are_capped_at_five():
    fotos = ("fotos.pdf", photo_catalog_pdf([("ZAP MH QA-1", 3), ("ZAP MH QA-1", 3), ("ZAP ZZ-5", 1)]))
    plan, summary = run(price_list(Row("ZAP QA1"), Row("ZAP QA2")), fotos)
    assert plan.photos_without_price == ["ZAP ZZ-5"]
    assert Product.objects.get(sku="ZAP QA1").images.count() == 5
    assert Product.objects.get(sku="ZAP QA2").images.count() == 1
    assert summary["photos"] == 6


def test_photo_catalog_alone_adds_photos_to_products_without_them(make_product):
    product = make_product(sku="ZAP QA1", brand="Gummi", base_price="100")
    fotos = ("fotos.pdf", photo_catalog_pdf([("ZAP QA-1", 2)]))
    run(fotos)
    run(fotos)
    assert product.images.count() == 2
    assert Product.objects.get().base_price == Decimal("100.00")


def test_staged_photos_are_removed_after_apply(django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        run(price_list(Row("QA1")))
    batch = ImportBatch.objects.get()
    assert service.staged_photos(batch)
    assert not any(default_storage.exists(path) for path in service.staged_photos(batch))


def upload_via_admin(client, *files):
    uploads = [SimpleUploadedFile(name, data, content_type="application/pdf") for name, data in files]
    return client.post(reverse("admin:importer_importbatch_add"), {"brand": "Gummi", "pdfs": uploads})


def test_admin_upload_preview_confirm(admin_client):
    assert admin_client.get(reverse("admin:importer_importbatch_add")).status_code == 200
    response = upload_via_admin(admin_client, price_list(Row("QA1"), Row("QA2", delivery="AGOTADO")))
    batch = ImportBatch.objects.get()
    assert batch.brand == "Gummi"
    preview = reverse("admin:importer_preview", args=[batch.pk])
    assert response.headers["Location"] == preview

    page = admin_client.get(preview)
    content = page.content.decode()
    assert "$ 10.000,00" in content
    assert "$ 8.000,00" in content
    assert not Product.objects.exists(), "the preview must not write"

    item = page.context["plan"].new[0]
    photo = admin_client.get(reverse("admin:importer_photo", args=[batch.pk, item.cover]))
    assert photo.headers["Content-Type"] == "image/jpeg"

    data = {"basis": "list", "pause": "on", "confirm": "", "fingerprint": page.context["plan"].fingerprint()}
    response = admin_client.post(preview, data)
    assert response.headers["Location"] == reverse("admin:catalog_product_changelist")
    assert Product.objects.count() == 2

    # A repeated submit does nothing.
    admin_client.post(preview, data)
    assert Product.objects.count() == 2
    assert admin_client.get(preview).status_code == 200
    assert admin_client.get(reverse("admin:importer_importbatch_changelist")).status_code == 200


def test_confirming_a_stale_preview_shows_it_again(admin_client, make_product):
    upload_via_admin(admin_client, price_list(Row("QA1")))
    batch = ImportBatch.objects.get()
    preview = reverse("admin:importer_preview", args=[batch.pk])
    fingerprint = admin_client.get(preview).context["plan"].fingerprint()
    make_product(sku="QA1", brand="Gummi", base_price="1")

    response = admin_client.post(preview, {"basis": "list", "confirm": "", "fingerprint": fingerprint})

    assert response.status_code == 200
    assert Product.objects.get().base_price == Decimal("1.00")
    batch.refresh_from_db()
    assert batch.status == ImportBatch.Status.STAGED


def test_discard(admin_client):
    upload_via_admin(admin_client, price_list(Row("QA1")))
    batch = ImportBatch.objects.get()
    admin_client.post(reverse("admin:importer_preview", args=[batch.pk]), {"discard": ""})
    batch.refresh_from_db()
    assert batch.status == ImportBatch.Status.DISCARDED
    assert not Product.objects.exists()


def test_bad_file_stages_nothing(admin_client):
    response = upload_via_admin(admin_client, price_list(Row("QA1")), ("x.pdf", b"nope"))
    assert "No se pudo leer" in response.content.decode()
    assert not ImportBatch.objects.exists()


@pytest.mark.parametrize("path", ["add/", "1/preview/", "1/photo/a.jpg"])
def test_import_screens_require_staff(client, path):
    response = client.get(f"/admin/importer/importbatch/{path}")
    assert response.status_code == 302
    assert "/admin/login/" in response.headers["Location"]
