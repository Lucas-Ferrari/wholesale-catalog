"""contracts/public-routes.md § GET /media/r/<filename> and § GET /healthz."""

import pytest

from catalog.models import ProductImage

pytestmark = pytest.mark.django_db


def test_existing_rendition_is_served_with_immutable_cache(client, make_product, make_image_file, tmp_media):
    image = ProductImage.objects.create(product=make_product(), original=make_image_file())
    response = client.get(f"/media/r/{image.rendition_480_filename}")
    assert response.status_code == 200
    assert response["Content-Type"] == "image/webp"
    assert response["Cache-Control"] == "public, max-age=31536000, immutable"
    assert b"".join(response.streaming_content)[:4] == b"RIFF"


@pytest.mark.parametrize(
    "path",
    [
        "/media/r/0123456789abcdef0123456789abcdef-480.webp",  # well-formed but missing
        "/media/r/not-a-rendition.webp",
        "/media/r/0123456789abcdef-640.webp",  # unknown width
        "/media/r/..%2F..%2Fdb.sqlite3",
        "/media/r/%2E%2E/originals/photo.jpg",
        "/media/originals/photo.jpg",
    ],
)
def test_anything_else_is_404(client, tmp_media, path):
    assert client.get(path).status_code == 404


def test_original_uploads_are_not_reachable(client, make_product, make_image_file, tmp_media):
    image = ProductImage.objects.create(product=make_product(), original=make_image_file())
    assert client.get(f"/media/{image.original.name}").status_code == 404
    assert client.get(f"/media/r/{image.original.name.split('/')[-1]}").status_code == 404


def test_rendition_view_only_allows_get(client, csrf_client, make_product, make_image_file, tmp_media):
    image = ProductImage.objects.create(product=make_product(), original=make_image_file())
    assert csrf_client.post(f"/media/r/{image.rendition_480_filename}").status_code == 405


def test_healthz(client, csrf_client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.content == b"ok"
    assert csrf_client.post("/healthz").status_code == 405
