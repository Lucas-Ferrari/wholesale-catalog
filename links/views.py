"""
Public views (contracts/public-routes.md). Read-only: GET/HEAD only (constitution IV).
"""

import re
from dataclasses import dataclass
from functools import wraps
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.db.models import Prefetch
from django.http import (
    FileResponse,
    Http404,
    HttpRequest,
    HttpResponse,
    HttpResponsePermanentRedirect,
)
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_safe

from catalog.models import Product, ProductImage
from catalog.pricing import final_price

from .models import ClientLink
from .ratelimit import client_ip, is_blocked, record_failure, retry_after

RENDITION_NAME = re.compile(r"^[a-f0-9]{16,64}-(480|1200)\.webp$")


@dataclass(frozen=True)
class Card:
    """What the client page needs for one product (prices computed here, never stored)."""

    product: Product
    cover: ProductImage | None
    discount_pct: Decimal
    final_price: Decimal
    position: int
    images: tuple[ProductImage, ...] = ()

    @property
    def color_options(self) -> list[tuple[str, int | None]]:
        """Each product color with the 1-based number of its photo in the gallery (None: no photo)."""
        photo_for = {}
        for number, image in enumerate(self.images, start=1):
            if image.color:
                photo_for.setdefault(image.color.casefold(), number)
        return [(name, photo_for.get(name.casefold())) for name in self.product.color_list]

    @property
    def has_discount(self) -> bool:
        return self.discount_pct > 0

    @property
    def is_available(self) -> bool:
        return self.product.is_available


def _private(response: HttpResponse) -> HttpResponse:
    """Headers every link page carries, in every state (contracts/public-routes.md)."""
    response["Cache-Control"] = "no-store"
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Referrer-Policy"] = "no-referrer"
    return response


def _private_view(view):
    """Private headers on every response of a link URL, including require_safe's 405."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        return _private(view(request, *args, **kwargs))

    return wrapper


# Public views are csrf_exempt: they never change state (GET/HEAD only), and without the
# exemption CsrfViewMiddleware answers a real browser's POST with 403 before `require_safe` can
# give the contract's 405 (contracts/public-routes.md). The admin keeps CSRF protection.


def _page(request: HttpRequest, template: str, context: dict | None = None, status: int = 200) -> HttpResponse:
    context = {"site_name": settings.SITE_NAME, **(context or {})}
    return _private(render(request, template, context, status=status))


def _cards(link: ClientLink) -> list[Card]:
    items = link.items.select_related("product").prefetch_related(
        Prefetch("product__images", queryset=ProductImage.objects.order_by("position", "id"))
    )
    cards = [
        Card(
            product=item.product,
            cover=item.product.cover,
            discount_pct=item.discount_pct,
            final_price=final_price(item.product.base_price, item.discount_pct),
            position=item.position,
            images=tuple(image for image in item.product.images.all() if image.rendition_1200),
        )
        for item in items
    ]
    # Available products first, then unavailable ones, each group by admin order (FR-012).
    return sorted(cards, key=lambda card: (not card.is_available, card.position))


def _absolute(path: str) -> str:
    return f"{settings.SITE_URL}{path}"


@csrf_exempt
@_private_view
@require_safe
def link_detail(request: HttpRequest, code: str, name: str | None = None) -> HttpResponse:
    link = ClientLink.objects.filter(code=code).first()

    if link is None:
        # Only unknown codes are rate-limited (research.md §7).
        ip = client_ip(request)
        if is_blocked(ip):
            response = _page(request, "links/too_many_requests.html", status=429)
            response["Retry-After"] = str(retry_after(ip))
            return response
        record_failure(ip)
        return _page(request, "links/link_not_found.html", status=404)

    if request.path != link.public_path:
        return _private(HttpResponsePermanentRedirect(link.public_path))

    if link.state != ClientLink.State.ACTIVE:
        return _page(request, "links/link_unavailable.html", status=410)

    cards = _cards(link)
    og_cover = next((card.cover for card in cards if card.is_available and card.cover), None)
    og_image = (
        _absolute(reverse("rendition", args=[og_cover.rendition_1200_filename]))
        if og_cover and og_cover.rendition_1200
        else ""
    )
    return _page(
        request,
        "links/link_detail.html",
        {"link": link, "cards": cards, "og_image": og_image, "og_url": _absolute(link.public_path)},
    )


@csrf_exempt
@require_safe
def rendition(request: HttpRequest, filename: str) -> HttpResponse:
    """Serve WebP renditions only. Originals have no public route (FR-003a)."""
    if not RENDITION_NAME.fullmatch(filename):
        raise Http404
    path = Path(settings.MEDIA_ROOT) / "renditions" / filename
    if not path.is_file():
        raise Http404
    response = FileResponse(path.open("rb"), content_type="image/webp")
    response["Cache-Control"] = "public, max-age=31536000, immutable"
    return response


@csrf_exempt
@require_safe
def healthz(request: HttpRequest) -> HttpResponse:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return HttpResponse("error", status=503, content_type="text/plain")
    return HttpResponse("ok", content_type="text/plain")


def not_found(request: HttpRequest, exception: Exception | None = None) -> HttpResponse:
    """handler404: the same generic page, no admin links (FR-014)."""
    return _page(request, "links/link_not_found.html", status=404)
