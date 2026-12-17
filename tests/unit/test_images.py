"""FR-003a: validation and WebP renditions (catalog/images.py)."""

from pathlib import Path

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from catalog.images import validate_image
from catalog.models import ProductImage

pytestmark = pytest.mark.django_db


def test_oversized_file_is_rejected(make_oversized_file):
    with pytest.raises(ValidationError, match="5 MB"):
        validate_image(make_oversized_file())


def test_non_image_with_jpg_extension_is_rejected():
    fake = SimpleUploadedFile("photo.jpg", b"definitely not an image", content_type="image/jpeg")
    with pytest.raises(ValidationError):
        validate_image(fake)


def test_unsupported_format_is_rejected():
    import io

    buffer = io.BytesIO()
    Image.new("RGB", (50, 50)).save(buffer, "GIF")
    gif = SimpleUploadedFile("anim.jpg", buffer.getvalue(), content_type="image/jpeg")
    with pytest.raises(ValidationError, match="Formato"):
        validate_image(gif)


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_supported_formats_are_accepted(make_image_file, fmt):
    validate_image(make_image_file(name=f"x.{fmt.lower()}", fmt=fmt))


def test_heic_is_accepted(make_heic_file):
    validate_image(make_heic_file())


def _media_path(tmp_media, relative: str) -> Path:
    return Path(tmp_media) / relative


def test_renditions_are_created_with_content_hash_names(make_product, make_image_file, tmp_media):
    image = ProductImage.objects.create(product=make_product(), original=make_image_file())
    assert image.rendition_480.startswith("renditions/")
    name_480 = Path(image.rendition_480).name
    name_1200 = Path(image.rendition_1200).name
    assert name_480.split("-")[0] == name_1200.split("-")[0]  # same content hash
    with Image.open(_media_path(tmp_media, image.rendition_480)) as small:
        assert small.format == "WEBP"
        assert small.width == 480
    with Image.open(_media_path(tmp_media, image.rendition_1200)) as large:
        assert large.width == 1200


def test_small_images_are_not_upscaled(make_product, make_image_file, tmp_media):
    image = ProductImage.objects.create(product=make_product(), original=make_image_file(size=(300, 200)))
    with Image.open(_media_path(tmp_media, image.rendition_1200)) as large:
        assert large.width == 300


def test_heic_upload_produces_webp(make_product, make_heic_file, tmp_media):
    image = ProductImage.objects.create(product=make_product(), original=make_heic_file())
    with Image.open(_media_path(tmp_media, image.rendition_480)) as small:
        assert small.format == "WEBP"


def test_replacing_the_original_regenerates_renditions(make_product, make_image_file, tmp_media):
    image = ProductImage.objects.create(product=make_product(), original=make_image_file(color=(255, 0, 0)))
    first = image.rendition_480
    image.original = make_image_file(name="other.jpg", color=(0, 0, 255))
    image.save()
    assert image.rendition_480 != first
    assert not _media_path(tmp_media, first).exists()  # old rendition cleaned up


def test_deleting_the_image_removes_its_files(make_product, make_image_file, tmp_media):
    image = ProductImage.objects.create(product=make_product(), original=make_image_file())
    paths = [
        _media_path(tmp_media, image.original.name),
        _media_path(tmp_media, image.rendition_480),
        _media_path(tmp_media, image.rendition_1200),
    ]
    assert all(path.exists() for path in paths)
    image.delete()
    assert not any(path.exists() for path in paths)


def test_shared_renditions_survive_deleting_one_image(make_product, make_image_file, tmp_media):
    product = make_product()
    first = ProductImage.objects.create(product=product, original=make_image_file(color=(1, 2, 3)))
    second = ProductImage.objects.create(product=product, original=make_image_file(color=(1, 2, 3)))
    assert first.rendition_480 == second.rendition_480
    first.delete()
    assert _media_path(tmp_media, second.rendition_480).exists()
