"""Upload -> preview -> confirm (spec 006 US1-US3, constitution VI). Synthetic files only."""

from decimal import Decimal

import pytest
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from catalog.models import Factory, Product
from importer import service
from importer.models import ImportBatch
from tests.support.supplier_pdfs import Row, photo_catalog_pdf, price_list_pdf

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("tmp_media")]

LINE = "URBANA HOMBRE"


def price_list(*rows: Row) -> tuple[str, bytes]:
    return "lista.pdf", price_list_pdf([(LINE, rows)])


def run(*uploads, pause=True, chosen=None):
    batch = service.stage(list(uploads), "Gummi")
    if chosen:
        service.assign_codes(batch, chosen)
    plan = service.plan_for(batch)
    summary = service.apply_batch(batch, pause, plan.fingerprint())
    return plan, summary


def test_staging_writes_no_product():
    service.stage([price_list(Row("QA1"))], "Gummi")
    assert not Product.objects.exists()


def test_one_product_per_code_with_merged_colors_and_photos():
    run(
        price_list(Row("ZAP MH QA1", "NEGRO"), Row("ZAP MH QA1", "AZUL"), Row("ZAP MH QA1", "ROJO", delivery="AGOTADO"))
    )
    product = Product.objects.get()
    assert (product.sku, product.name, product.factory.name, product.category) == (
        "ZAP MH QA1",
        "ZAP MH QA1",
        "Gummi",
        LINE,
    )
    assert (product.colors, product.size_curve, product.status) == ("NEGRO, AZUL", "39/45", Product.Status.ACTIVE)
    assert (product.base_price, product.currency) == (Decimal("10000.00"), "ARS")
    assert product.images.count() == 3


def test_colors_discounted_differently_are_not_a_conflict():
    plan, _ = run(price_list(Row("QA1", "NEGRO"), Row("QA1", "ROJO", discount="50%", final="$ 5.000")))
    assert not plan.flagged
    assert plan.new[0].color_discounts == [("NEGRO", Decimal(20)), ("ROJO", Decimal(50))]
    assert Product.objects.get().base_price == Decimal("10000.00")


def assigned(plan):
    return [(a.code, a.target, a.manual) for a in plan.assignments]


def test_photo_code_with_an_extra_suffix_or_digit_goes_to_the_list_code():
    fotos = ("fotos.pdf", photo_catalog_pdf([("ZAP MH QA-01XY", 2), ("ZAP MH QB-211", 1), ("ZAP QC-110", 1)]))
    lista = price_list(Row("ZAP QA01"), Row("ZAP QB21"), Row("ZAP QC11"), Row("ZAP QC112"))
    plan, _ = run(lista, fotos)

    assert assigned(plan) == [
        ("ZAP MH QA-01XY", "QA01", False),
        ("ZAP MH QB-211", "QB21", False),
        ("ZAP QC-110", "", False),  # QC110 can be a sibling of QC11 and QC112
    ]
    assert Product.objects.get(sku="ZAP QA01").images.count() == 2
    assert not Product.objects.filter(sku__contains="XY").exists()


@pytest.mark.parametrize(("choice", "images"), [("QA2", (1, 2)), ("", (1, 1))])
def test_admin_choice_replaces_the_automatic_assignment(choice, images):
    fotos = ("fotos.pdf", photo_catalog_pdf([("ZAP QA1XY", 2)]))
    plan, _ = run(price_list(Row("QA1"), Row("QA2")), fotos, chosen={"QA1XY": choice})
    assert assigned(plan) == [("ZAP QA1XY", choice, True)]
    # Without the catalog, each product keeps its one photo from the list.
    assert tuple(Product.objects.get(sku=sku).images.count() for sku in ("QA1", "QA2")) == images


def test_admin_reviews_assignments_before_they_are_applied(admin_client):
    fotos = ("fotos.pdf", photo_catalog_pdf([("ZAP NADA-7", 1)]))
    upload_via_admin(admin_client, price_list(Row("QA1")), fotos)
    preview = reverse("admin:importer_preview", args=[ImportBatch.objects.get().pk])
    page = admin_client.get(preview)
    assert 'name="assign-NADA7"' in page.content.decode()

    # Confirming with a choice that was never previewed saves it and shows the preview again.
    data = {"confirm": "", "assign-NADA7": "QA1", "fingerprint": page.context["plan"].fingerprint()}
    assert admin_client.post(preview, data).headers["Location"] == preview
    assert not Product.objects.exists()
    plan = admin_client.get(preview).context["plan"]
    assert (assigned(plan), plan.new[0].photo_codes) == ([("ZAP NADA-7", "QA1", True)], ["ZAP NADA-7"])

    admin_client.post(preview, data | {"fingerprint": plan.fingerprint()})
    assert Product.objects.get().images.count() == 1


def test_no_importer_screen_says_final(admin_client):
    upload_via_admin(admin_client, price_list(Row("QA1", final="$ 9.000")))
    preview = reverse("admin:importer_preview", args=[ImportBatch.objects.get().pk])
    for url in (preview, reverse("admin:importer_importbatch_add")):
        content = admin_client.get(url).content.decode()
        main = content[content.index('id="content') :]
        assert "final" not in main.lower()


def test_reimport_changes_nothing_and_a_new_list_updates_the_price():
    old = price_list(Row("ZAP MH QA1"))
    run(old)
    plan, summary = run(old)
    assert (len(plan.unchanged), summary["new"], summary["updated"]) == (1, 0, 0)

    plan, summary = run(price_list(Row("ZAP QA-1", price="$ 12.000", final="$ 9.600")))
    assert [(i.old_price, i.price) for i in plan.price_changes] == [(Decimal("10000.00"), Decimal("12000.00"))]
    product = Product.objects.get()
    assert (product.base_price, product.sku, product.images.count()) == (Decimal("12000.00"), "ZAP MH QA1", 1)


def test_conflicting_price_is_flagged_and_not_applied(make_product, make_factory):
    make_product(sku="QA2", factory=make_factory("Gummi"), base_price="500")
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


def test_missing_and_deleted_products_are_only_reported(make_product, make_factory):
    absent = make_product(sku="QA9", factory=make_factory("Gummi"), category=LINE)
    other_line = make_product(sku="QA8", factory=make_factory("Gummi"), category="OTRA")
    deleted = make_product(sku="QA1", factory=make_factory("Gummi"), status=Product.Status.DELETED, base_price="5")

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


def test_photo_catalog_alone_adds_photos_to_products_without_them(make_product, make_factory):
    product = make_product(sku="ZAP QA1", factory=make_factory("Gummi"), base_price="100")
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


# --- Factories and products already loaded by hand (specs/007) --------------------------------


def test_missing_factory_is_created_on_confirm_only():
    batch = service.stage([price_list(Row("QA1"))], "Gummi")
    plan = service.plan_for(batch)
    assert plan.factory is None
    assert not Factory.objects.exists()

    service.apply_batch(batch, True, plan.fingerprint())

    assert Product.objects.get().factory == Factory.objects.get(name="Gummi")


def test_existing_factory_is_matched_ignoring_case(make_factory, make_product):
    factory = make_factory("GUMMI")
    product = make_product(sku="QA1", factory=factory, base_price="1", colors="Negro", size_curve="39-45")

    plan, summary = run(price_list(Row("QA1", "NEGRO")))

    assert (Factory.objects.count(), Product.objects.count(), summary["new"]) == (1, 1, 0)
    product.refresh_from_db()
    # Hand-typed colors and curve that only differ in case or separators are kept.
    assert (product.base_price, product.colors, product.size_curve) == (Decimal("10000.00"), "Negro", "39-45")
    assert plan.updates[0].changes == ["precio", f"categoría: {LINE}", "1 foto(s)"]


def test_product_without_sku_is_matched_by_its_name_and_gets_the_code(make_factory, make_product):
    product = make_product(name="zap qa-1", factory=make_factory("Gummi"), base_price="1")

    _, summary = run(price_list(Row("QA1")))
    plan, again = run(price_list(Row("QA1")))

    product.refresh_from_db()
    assert (product.name, product.sku, product.base_price) == ("zap qa-1", "QA1", Decimal("10000.00"))
    assert (Product.objects.count(), summary["new"], again["updated"], len(plan.unchanged)) == (1, 0, 0, 1)


@pytest.mark.parametrize(
    ("factory", "name", "sku", "reason"),
    [
        ("Gummi", "Zapatilla QA1 urbana", "", "no tiene SKU"),
        ("Otra", "Modelo", "QA1", "otra fábrica (Otra)"),
        ("Otra", "QA1", "", "otra fábrica (Otra)"),
    ],
)
def test_a_possible_duplicate_is_not_created(make_factory, make_product, factory, name, sku, reason):
    make_product(name=name, sku=sku, factory=make_factory(factory))

    plan, summary = run(price_list(Row("QA1")))

    assert (summary["new"], Product.objects.count()) == (0, 1)
    assert reason in plan.skipped[0].flags[-1]


def test_preview_says_whether_the_factory_will_be_created(admin_client, make_factory):
    upload_via_admin(admin_client, price_list(Row("QA1")))
    preview = reverse("admin:importer_preview", args=[ImportBatch.objects.get().pk])
    assert "se crea al confirmar" in admin_client.get(preview).content.decode()

    make_factory("gummi")
    assert "se crea al confirmar" not in admin_client.get(preview).content.decode()


def upload_via_admin(client, *files):
    uploads = [SimpleUploadedFile(name, data, content_type="application/pdf") for name, data in files]
    return client.post(reverse("admin:importer_importbatch_add"), {"factory": "Gummi", "pdfs": uploads})


def test_admin_upload_preview_confirm(admin_client):
    assert admin_client.get(reverse("admin:importer_importbatch_add")).status_code == 200
    response = upload_via_admin(admin_client, price_list(Row("QA1"), Row("QA2", delivery="AGOTADO")))
    batch = ImportBatch.objects.get()
    assert batch.factory_name == "Gummi"
    preview = reverse("admin:importer_preview", args=[batch.pk])
    assert response.headers["Location"] == preview

    page = admin_client.get(preview)
    content = page.content.decode()
    assert "$ 10.000,00" in content
    assert "$ 8.000,00" not in content
    assert not Product.objects.exists(), "the preview must not write"

    item = page.context["plan"].new[0]
    photo = admin_client.get(reverse("admin:importer_photo", args=[batch.pk, item.cover]))
    assert photo.headers["Content-Type"] == "image/jpeg"

    data = {"pause": "on", "confirm": "", "fingerprint": page.context["plan"].fingerprint()}
    response = admin_client.post(preview, data)
    assert response.headers["Location"] == reverse("admin:catalog_product_changelist")
    assert Product.objects.count() == 2

    # A repeated submit does nothing.
    admin_client.post(preview, data)
    assert Product.objects.count() == 2
    assert admin_client.get(preview).status_code == 200
    assert admin_client.get(reverse("admin:importer_importbatch_changelist")).status_code == 200


def test_confirming_a_stale_preview_shows_it_again(admin_client, make_product, make_factory):
    upload_via_admin(admin_client, price_list(Row("QA1")))
    batch = ImportBatch.objects.get()
    preview = reverse("admin:importer_preview", args=[batch.pk])
    fingerprint = admin_client.get(preview).context["plan"].fingerprint()
    make_product(sku="QA1", factory=make_factory("Gummi"), base_price="1")

    response = admin_client.post(preview, {"confirm": "", "fingerprint": fingerprint})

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
