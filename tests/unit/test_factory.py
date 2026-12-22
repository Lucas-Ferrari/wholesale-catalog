"""Factory key and model rules (data-model.md § Factory, § Product changed; research.md §2, §4)."""

import unicodedata
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from catalog.models import Factory, Product, ProductImage, factory_key

DUPLICATE = "Ya existe una fábrica con ese nombre."


def _product(factory: Factory | None, **overrides) -> Product:
    data = {"name": "Zapatilla Runner", "base_price": Decimal("48237.50"), "factory": factory}
    data.update(overrides)
    return Product.objects.create(**data)


# --- factory_key() --------------------------------------------------------------------------


class TestFactoryKey:
    def test_ignores_case_and_surrounding_spaces(self):
        assert factory_key("ÑANDÚ") == factory_key("ñandú ")

    def test_merges_precomposed_and_decomposed_accents(self):
        precomposed = unicodedata.normalize("NFC", "Fábrica")
        decomposed = unicodedata.normalize("NFD", "Fábrica")
        assert precomposed != decomposed
        assert factory_key(precomposed) == factory_key(decomposed)

    def test_casefolds_sharp_s(self):
        assert factory_key("Straße") == "strasse"

    def test_keeps_internal_whitespace(self):
        assert factory_key("Calzados  Sur") != factory_key("Calzados Sur")


# --- Factory model --------------------------------------------------------------------------


@pytest.mark.django_db
class TestFactoryModel:
    def test_save_trims_name_and_sets_key(self):
        factory = Factory.objects.create(name="  Calzados Sur  ")
        factory.refresh_from_db()
        assert factory.name == "Calzados Sur"
        assert factory.name_key == "calzados sur"

    def test_str_is_name(self):
        assert str(Factory(name="Calzados Sur")) == "Calzados Sur"

    def test_clean_rejects_case_and_space_variant(self):
        Factory.objects.create(name="Calzados Sur")
        duplicate = Factory(name="calzados sur ")
        with pytest.raises(ValidationError) as excinfo:
            duplicate.full_clean()
        assert excinfo.value.message_dict == {"name": [DUPLICATE]}

    def test_editing_without_renaming_is_not_a_duplicate(self):
        factory = Factory.objects.create(name="Calzados Sur")
        factory.contact = "11 5555-0000"
        factory.full_clean()

    def test_direct_duplicate_insert_raises_integrity_error(self):
        Factory.objects.create(name="Calzados Sur")
        with pytest.raises(IntegrityError), transaction.atomic():
            Factory.objects.create(name="CALZADOS SUR")

    def test_name_up_to_120_chars_is_valid(self):
        Factory(name="a" * 120).full_clean()

    def test_name_over_120_chars_is_invalid(self):
        with pytest.raises(ValidationError) as excinfo:
            Factory(name="a" * 121).full_clean()
        assert "name" in excinfo.value.message_dict

    @pytest.mark.parametrize("name", ["", "   "])
    def test_blank_name_is_invalid(self, name):
        with pytest.raises(ValidationError) as excinfo:
            Factory(name=name).full_clean()
        assert "name" in excinfo.value.message_dict

    @pytest.mark.parametrize("status", [Product.Status.ACTIVE, Product.Status.PAUSED, Product.Status.DELETED])
    def test_factory_with_products_in_any_status_cannot_be_deleted(self, status):
        factory = Factory.objects.create(name="Calzados Sur")
        _product(factory, status=status)
        with pytest.raises(ProtectedError):
            factory.delete()
        assert Factory.objects.filter(pk=factory.pk).exists()

    def test_empty_factory_can_be_deleted(self):
        factory = Factory.objects.create(name="Calzados Sur")
        factory.delete()
        assert not Factory.objects.exists()


# --- Product.factory ------------------------------------------------------------------------


@pytest.mark.django_db
class TestProductFactory:
    def test_product_without_factory_cannot_be_saved(self):
        with pytest.raises(IntegrityError), transaction.atomic():
            _product(None)

    def test_str_includes_factory_name(self):
        product = _product(Factory.objects.create(name="Calzados Sur"), name="Runner Pro")
        assert str(product) == "Runner Pro (Calzados Sur)"


@pytest.mark.django_db
def test_a_stored_color_tag_survives_the_color_leaving_the_product(make_product, make_image_file, tmp_media):
    """A price list import drops sold-out colors; the tagged photo must not block later edits."""
    product = make_product(colors="Negro, Rojo")
    image = ProductImage.objects.create(product=product, original=make_image_file(), color="Rojo")
    product.colors = "Negro"
    product.save()

    image.full_clean()

    image.color = "Verde"
    with pytest.raises(ValidationError):
        image.full_clean()
