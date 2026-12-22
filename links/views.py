"""
Public views (contracts/public-routes.md). Read-only: GET/HEAD only (constitution IV).
"""

import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode

from django.conf import settings
from django.db import connection
from django.db.models import F, Prefetch
from django.http import (
    FileResponse,
    Http404,
    HttpRequest,
    HttpResponse,
    HttpResponsePermanentRedirect,
)
from django.shortcuts import render
from django.urls import reverse
from django.utils.text import slugify
from django.views.decorators.gzip import gzip_page

from catalog.models import Product, ProductImage
from catalog.pricing import final_price

from .http import apply_public_headers, public_response
from .models import ClientLink
from .ratelimit import client_ip, is_blocked, record_failure, retry_after

RENDITION_NAME = re.compile(r"^[a-f0-9]{16,64}-(480|1200)\.webp$")


@dataclass(frozen=True)
class Card:
    """What the client page needs for one product (prices computed here, never stored)."""

    product: Product
    # Only the factory's name is read: nothing else about a factory may reach a public page.
    factory_name: str
    cover: ProductImage | None
    discount_pct: Decimal
    final_price: Decimal
    position: int
    images: tuple[ProductImage, ...] = ()

    @property
    def color_options(self) -> list[tuple[str, int | None]]:
        """Each product color with the 1-based number of its photo in the gallery (None: no photo)."""
        photo_for: dict[str, int] = {}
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


@dataclass(frozen=True)
class Group:
    """The products of one link that share marca (the factory's name) and línea (`Product.category`)."""

    brand: str
    line: str
    cards: list[Card]

    @property
    def title(self) -> str:
        return f"{self.brand} · {self.line}" if self.line else self.brand

    @property
    def query(self) -> str:
        return urlencode({"marca": self.brand, "linea": self.line})

    @property
    def is_available(self) -> bool:
        return any(card.is_available for card in self.cards)

    @property
    def cover(self) -> ProductImage | None:
        """First image in display order, so an available product's photo wins."""
        return next((card.cover for card in self.cards if card.cover and card.cover.rendition_480), None)


def _page(request: HttpRequest, template: str, context: dict | None = None, status: int = 200) -> HttpResponse:
    context = {"site_name": settings.SITE_NAME, **(context or {})}
    return render(request, template, context, status=status)


def _cards(link: ClientLink) -> list[Card]:
    items = (
        link.items.select_related("product")
        .annotate(factory_name=F("product__factory__name"))  # never load the Factory object here
        .prefetch_related(Prefetch("product__images", queryset=ProductImage.objects.order_by("position", "id")))
    )
    cards = [
        Card(
            product=item.product,
            factory_name=item.factory_name,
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


def _groups(cards: list[Card]) -> list[Group]:
    """Split into (marca, línea) groups, keeping the card order inside each (specs/005 FR-502, FR-503)."""
    by_key: dict[tuple[str, str], list[Card]] = {}
    for card in cards:
        key = (card.factory_name, card.product.category.strip())
        by_key.setdefault(key, []).append(card)
    groups = [Group(brand, line, members) for (brand, line), members in by_key.items()]
    # Alphabetical ignoring case and accents; groups with nothing available go last.
    return sorted(groups, key=lambda g: (not g.is_available, slugify(g.brand), g.brand, slugify(g.line), g.line))


def _selected_group(request: HttpRequest, groups: list[Group]) -> Group | None:
    wanted = (request.GET.get("marca", "").strip(), request.GET.get("linea", "").strip())
    if "linea" not in request.GET:
        return None
    return next((group for group in groups if (group.brand, group.line) == wanted), None)


def _absolute(path: str) -> str:
    return f"{settings.SITE_URL}{path}"


@public_response
@gzip_page  # links can hold hundreds of products (specs/005 FR-508)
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
        query = request.META.get("QUERY_STRING", "")
        return HttpResponsePermanentRedirect(f"{link.public_path}?{query}" if query else link.public_path)

    if link.state != ClientLink.State.ACTIVE:
        return _page(request, "links/link_unavailable.html", status=410)

    cards = _cards(link)
    og_cover = next((card.cover for card in cards if card.is_available and card.cover), None)
    og_image = (
        _absolute(reverse("rendition", args=[og_cover.rendition_1200_filename]))
        if og_cover and og_cover.rendition_1200
        else ""
    )

    # Which of the three pages (specs/005 plan.md): one group or less is always the plain product list.
    groups = _groups(cards)
    mode, group = "products", None
    if len(groups) > 1:
        if request.GET.get("ver") == "todo":
            mode = "all"
        elif group := _selected_group(request, groups):
            mode = "group"
        else:
            mode = "index"

    return _page(
        request,
        "links/link_detail.html",
        {
            "link": link,
            "mode": mode,
            "group": group,
            "groups": groups,
            "cards": group.cards if group else cards,
            "total": len(cards),
            "og_image": og_image,
            "og_url": _absolute(link.public_path),
        },
    )


# Filenames carry a content hash, so a cached image can never be stale.
@public_response(cache_control="public, max-age=31536000, immutable")
def rendition(request: HttpRequest, filename: str) -> FileResponse:
    """Serve WebP renditions only. Originals have no public route (FR-003a)."""
    if not RENDITION_NAME.fullmatch(filename):
        raise Http404
    path = Path(settings.MEDIA_ROOT) / "renditions" / filename
    if not path.is_file():
        raise Http404
    return FileResponse(path.open("rb"), content_type="image/webp")


@public_response
def healthz(request: HttpRequest) -> HttpResponse:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return HttpResponse("error", status=503, content_type="text/plain")
    return HttpResponse("ok", content_type="text/plain")


def not_found(request: HttpRequest, exception: Exception | None = None) -> HttpResponse:
    """handler404: the same generic page, no admin links (FR-014). Answers any method with 404."""
    return apply_public_headers(_page(request, "links/link_not_found.html", status=404))
