"""Products are never physically deleted (FR-002); images still can be."""

import pytest
from django.db import transaction

from catalog.models import Product, ProductDeletionError, ProductImage

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "delete",
    [
        lambda product: product.delete(),
        lambda product: Product.objects.all().delete(),
        lambda product: Product.objects.filter(pk=product.pk).delete(),
        lambda product: Product.objects.delete(),
        lambda product: Product._base_manager.filter(pk=product.pk).delete(),
    ],
    ids=["instance", "queryset_all", "queryset_filter", "manager", "base_manager"],
)
def test_product_cannot_be_deleted(make_product, delete):
    product = make_product()
    # atomic(): the signal backstop aborts Django's delete transaction.
    with pytest.raises(ProductDeletionError, match='status="deleted"'), transaction.atomic():
        delete(product)
    assert Product.objects.filter(pk=product.pk).exists()


def test_product_images_can_still_be_deleted(make_product, make_image_file, tmp_media):
    product = make_product()
    ProductImage.objects.create(product=product, original=make_image_file())
    product.images.all().delete()
    assert not product.images.exists()
