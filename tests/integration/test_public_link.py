"""US3 scenarios 1–6 and contracts/public-routes.md § GET /c/..."""

import re
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from catalog.models import Product, ProductImage

pytestmark = pytest.mark.django_db


def _html(response) -> str:
    return response.content.decode()


def _card_names(html: str) -> list[str]:
    return re.findall(r'<h2 class="card__name">([^<]+)</h2>', html)


def test_active_link_renders_discounted_and_plain_prices(client, make_product, make_link):
    discounted = make_product(name="Runner", base_price="48237.50")
    plain = make_product(name="Clásica", base_price="10000.00")
    link = make_link(items=[(discounted, "15"), (plain, "0")])

    response = client.get(link.public_path)
    html = _html(response)

    assert response.status_code == 200
    assert "Catálogo para Zapatería Núñez" in html
    # Discounted: struck-through base price, prominent final price, badge.
    assert '<s class="price__base">$ 48.237,50</s>' in html
    assert '<strong class="price__final">$ 41.001,88</strong>' in html
    assert "-15%" in html
    # 0 %: only the base price, never struck through.
    assert '<strong class="price__final">$ 10.000,00</strong>' in html
    assert '<s class="price__base">$ 10.000,00</s>' not in html


def test_unavailable_products_are_labeled_and_sorted_last(client, make_product, make_link):
    paused = make_product(name="Pausado", status=Product.Status.PAUSED)
    active_a = make_product(name="Activo A")
    deleted = make_product(name="Eliminado", status=Product.Status.DELETED)
    active_b = make_product(name="Activo B")
    link = make_link(items=[(paused, "0"), (active_a, "0"), (deleted, "0"), (active_b, "0")])

    html = _html(client.get(link.public_path))

    assert _card_names(html) == ["Activo A", "Activo B", "Pausado", "Eliminado"]
    assert html.count("No disponible") == 2


def test_unavailable_products_hide_price_and_discount(client, make_product, make_link):
    paused = make_product(name="Pausado", base_price="12345.00", status=Product.Status.PAUSED)
    link = make_link(items=[(paused, "20")])
    html = _html(client.get(link.public_path))
    assert "price__final" not in html
    assert "price__base" not in html
    assert "12.345" not in html
    assert "-20%" not in html


def test_all_products_unavailable_still_renders(client, make_product, make_link):
    link = make_link(
        items=[
            (make_product(name="Uno", status=Product.Status.PAUSED), "10"),
            (make_product(name="Dos", status=Product.Status.DELETED), "0"),
        ]
    )
    response = client.get(link.public_path)
    assert response.status_code == 200
    assert _html(response).count("No disponible") == 2


def test_blank_optional_fields_and_missing_images_leave_no_placeholders(client, make_product, make_link):
    link = make_link(items=[(make_product(name="Mínimo"), "0")])
    html = _html(client.get(link.public_path))
    for label in ("SKU", "Talles", "Mínimo por pedido", "Colores", "Categoría"):
        assert f"<dt>{label}</dt>" not in html
    assert "<img" not in html
    assert "card__image" not in html


def test_filled_optional_fields_are_shown(client, make_product, make_link):
    product = make_product(sku="ZR-100", size_curve="35-40", min_bundle_qty=6, colors="Negro, Blanco")
    html = _html(client.get(make_link(items=[(product, "0")]).public_path))
    assert "<dt>SKU</dt>" in html and "ZR-100" in html
    assert "<dt>Talles</dt>" in html and "35-40" in html
    assert "<dt>Mínimo por pedido</dt>" in html


def test_base_price_change_shows_on_the_next_request(client, make_product, make_link):
    product = make_product(base_price="1000.00")
    link = make_link(items=[(product, "10")])
    assert "$ 900,00" in _html(client.get(link.public_path))
    product.base_price = Decimal("2000.00")
    product.save()
    html = _html(client.get(link.public_path))
    assert "$ 1.800,00" in html
    assert "$ 900,00" not in html


def test_link_page_headers(client, make_product, make_link):
    response = client.get(make_link(items=[(make_product(), "0")]).public_path)
    assert response["Cache-Control"] == "no-store"
    assert response["X-Robots-Tag"] == "noindex, nofollow"
    assert response["Referrer-Policy"] == "no-referrer"
    html = _html(response)
    assert '<meta name="robots" content="noindex, nofollow">' in html
    assert "/static/admin/" not in html
    # 002 (US4) allows exactly two scripts, both theme-only: the inline head script and the
    # deferred static theme.js (tests/integration/test_public_theme.py has the full contract).
    assert html.count("<script") == 2
    assert html.count("<script>") == 1
    assert re.search(r'<script src="[^"]*public/theme\.js" defer></script>', html)


def test_open_graph_tags_on_active_links(client, make_product, make_link, make_image_file, tmp_media, settings):
    settings.SITE_URL = "https://catalogo.example"
    settings.SITE_NAME = "Calzados Mayorista"
    no_image = make_product(name="Sin foto")
    with_image = make_product(name="Con foto")
    image = ProductImage.objects.create(product=with_image, original=make_image_file())
    link = make_link(items=[(no_image, "0"), (with_image, "0")])

    html = _html(client.get(link.public_path))

    assert '<meta property="og:title" content="Catálogo para Zapatería Núñez">' in html
    assert '<meta property="og:description" content="2 productos">' in html
    assert '<meta property="og:site_name" content="Calzados Mayorista">' in html
    assert f'content="https://catalogo.example/media/r/{image.rendition_1200_filename}"' in html


@pytest.mark.parametrize("state", ["deactivated", "expired"])
def test_unavailable_links_return_410_without_client_data(client, make_product, make_link, state):
    product = make_product(name="Secreto", base_price="12345.00")
    if state == "deactivated":
        link = make_link(items=[(product, "10")], is_active=False)
    else:
        link = make_link(items=[(product, "10")], expires_on=timezone.localdate() - timedelta(days=1))

    response = client.get(link.public_path)
    html = _html(response)

    assert response.status_code == 410
    assert "ya no está disponible" in html
    assert "Zapatería Núñez" not in html
    assert "Secreto" not in html
    assert "12.345" not in html
    assert response["Cache-Control"] == "no-store"


def test_link_expiring_today_is_still_open(client, make_product, make_link):
    link = make_link(items=[(make_product(), "0")], expires_on=timezone.localdate())
    assert client.get(link.public_path).status_code == 200


def test_unknown_code_returns_404_without_admin_links(client):
    response = client.get("/c/zzzzzzzz/")
    assert response.status_code == 404
    html = _html(response)
    assert "Link no encontrado" in html
    assert "/admin" not in html


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_only_get_and_head_are_allowed(csrf_client, make_product, make_link, method):
    link = make_link(items=[(make_product(), "0")])
    response = getattr(csrf_client, method)(link.public_path)
    assert response.status_code == 405
    assert response["Allow"] == "GET, HEAD"
    # Link URLs keep the private headers in every outcome (contracts/public-routes.md).
    assert response["Cache-Control"] == "no-store"
    assert response["X-Robots-Tag"] == "noindex, nofollow"
    assert response["Referrer-Policy"] == "no-referrer"


def test_post_to_an_unknown_code_is_405_and_not_counted(csrf_client):
    for _ in range(25):  # more than the failed-lookup limit
        assert csrf_client.post("/c/zzzzzzzz/").status_code == 405
    assert csrf_client.get("/c/zzzzzzzz/").status_code == 404


def test_head_is_allowed(client, make_product, make_link):
    link = make_link(items=[(make_product(), "0")])
    assert client.head(link.public_path).status_code == 200


def test_admin_keeps_csrf_protection(csrf_client):
    response = csrf_client.post("/admin/login/", {"username": "x", "password": "y"})
    assert response.status_code == 403


def test_product_with_images_has_detail_popover_with_every_photo(
    client, make_product, make_link, make_image_file, tmp_media
):
    product = make_product(name="Galería")
    for position in range(3):
        ProductImage.objects.create(product=product, original=make_image_file(), position=position)
    html = _html(client.get(make_link(items=[(product, "0")]).public_path))
    assert f'popovertarget="detalle-{product.pk}"' in html
    assert f'id="detalle-{product.pk}" popover' in html
    assert html.count('class="detail__image"') == 3
    assert html.count('class="detail__thumb"') == 3
    assert "3 fotos" in html


def test_product_without_images_has_no_detail_popover(client, make_product, make_link):
    html = _html(client.get(make_link(items=[(make_product(), "0")]).public_path))
    assert "popover" not in html


def test_color_with_photo_links_to_it_and_color_without_photo_is_plain(
    client, make_product, make_link, make_image_file, tmp_media
):
    product = make_product(name="Colores", colors="Negro, Blanco")
    ProductImage.objects.create(product=product, original=make_image_file(), position=0)
    ProductImage.objects.create(product=product, original=make_image_file(), position=1, color="Negro")
    html = _html(client.get(make_link(items=[(product, "0")]).public_path))
    assert f'<a class="chip chip--link" href="#foto-{product.pk}-2">Negro</a>' in html
    assert '<span class="chip">Blanco</span>' in html


def test_image_color_must_be_one_of_the_product_colors(make_product, make_image_file, tmp_media):
    from django.core.exceptions import ValidationError

    product = make_product(colors="Negro, Blanco")
    image = ProductImage(product=product, original=make_image_file(), color="negro")
    image.clean()
    assert image.color == "Negro"
    with pytest.raises(ValidationError):
        ProductImage(product=product, original=make_image_file(), color="Rojo").clean()
