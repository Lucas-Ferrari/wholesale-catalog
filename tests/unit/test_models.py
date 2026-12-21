from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from catalog.models import Product, ProductImage
from links.models import ClientLink, LinkItem

pytestmark = pytest.mark.django_db


def test_discount_check_constraint_rejects_values_above_60(make_product, make_link):
    link = make_link(items=[])
    product = make_product()
    with pytest.raises(IntegrityError), transaction.atomic():
        LinkItem.objects.create(link=link, product=product, discount_pct=Decimal("60.01"))


def test_discount_check_constraint_rejects_negative_values(make_product, make_link):
    link = make_link(items=[])
    product = make_product()
    with pytest.raises(IntegrityError), transaction.atomic():
        LinkItem.objects.create(link=link, product=product, discount_pct=Decimal("-0.01"))


def test_product_is_unique_per_link(make_product, make_link):
    product = make_product()
    link = make_link(items=[(product, "10")])
    with pytest.raises(IntegrityError), transaction.atomic():
        LinkItem.objects.create(link=link, product=product, discount_pct=Decimal("5"))


def test_code_is_assigned_on_create_and_never_changes():
    link = ClientLink.objects.create(client_label="Zapatería Núñez")
    original = link.code
    assert len(original) == 8
    link.client_label = "Zapatería Núñez SRL"
    link.save()
    link.refresh_from_db()
    assert link.code == original


def test_public_path_with_name():
    link = ClientLink.objects.create(client_label="Zapatería Núñez")
    assert link.public_path == f"/c/zapateria-nunez-{link.code}/"


def test_public_path_without_name():
    link = ClientLink.objects.create(client_label="¡¿!?")
    assert link.public_path == f"/c/{link.code}/"


@pytest.mark.parametrize(
    ("status", "available"),
    [(Product.Status.ACTIVE, True), (Product.Status.PAUSED, False), (Product.Status.DELETED, False)],
)
def test_product_is_available_only_when_active(make_product, status, available):
    assert make_product(status=status).is_available is available


def test_product_base_price_must_be_positive(make_product):
    product = make_product()
    product.base_price = Decimal("0")
    with pytest.raises(ValidationError):
        product.full_clean()


def test_sixth_image_is_rejected_by_clean(make_product, make_image_file, tmp_media):
    product = make_product()
    for position in range(5):
        ProductImage.objects.create(product=product, original=make_image_file(), position=position)
    sixth = ProductImage(product=product, original=make_image_file(), position=5)
    with pytest.raises(ValidationError):
        sixth.clean()
