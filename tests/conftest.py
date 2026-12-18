"""
Shared fixtures (tasks.md T017).

pytest-django already provides `client`, `admin_user` and `admin_client` (an authenticated
superuser), so those aren't redefined here.
"""

import io
import os
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image

ART = ZoneInfo("America/Argentina/Buenos_Aires")


@pytest.fixture(autouse=True)
def _plain_static_storage(settings):
    """Tests don't run collectstatic, so the manifest storage would fail on {% static %}."""
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def csrf_client():
    """A client that enforces CSRF like a real browser (Django's default test client skips it).

    Public routes must answer non-GET/HEAD methods with 405, not CsrfViewMiddleware's 403.
    """
    from django.test import Client

    return Client(enforce_csrf_checks=True)


@pytest.fixture
def tmp_media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"
    return settings.MEDIA_ROOT


DEFAULT_FACTORY = "Fábrica Sur"


@pytest.fixture
def make_factory(db):
    """make_factory(name=..., contact=..., notes=...); the same name (any case/spaces) → same factory."""
    from catalog.models import Factory, factory_key

    def _make(name: str = DEFAULT_FACTORY, contact: str = "", notes: str = ""):
        factory, _ = Factory.objects.get_or_create(
            name_key=factory_key(name), defaults={"name": name, "contact": contact, "notes": notes}
        )
        return factory

    return _make


@pytest.fixture
def make_product(db, make_factory):
    from catalog.models import Product

    def _make(**overrides):
        data = {
            "name": "Zapatilla Runner",
            "base_price": Decimal("48237.50"),
        }
        data.update(overrides)
        if "factory" not in data:
            data["factory"] = make_factory(DEFAULT_FACTORY)
        if isinstance(data["base_price"], (int, str)):
            data["base_price"] = Decimal(str(data["base_price"]))
        return Product.objects.create(**data)

    return _make


@pytest.fixture
def make_link(db):
    """make_link(items=[(product, "15"), ...], client_label=..., ...)."""
    from links.models import ClientLink, LinkItem

    def _make(items=(), **overrides):
        data = {"client_label": "Zapatería Núñez"}
        data.update(overrides)
        link = ClientLink.objects.create(**data)
        for position, (product, discount) in enumerate(items):
            LinkItem.objects.create(
                link=link, product=product, discount_pct=Decimal(str(discount)), position=position
            )
        return link

    return _make


@pytest.fixture
def frozen_localdate(monkeypatch):
    """frozen_localdate(datetime(2026, 12, 20, 23, 59, 59)) → that instant, Argentina time."""

    def _freeze(local_naive: datetime):
        aware = local_naive.replace(tzinfo=ART)
        monkeypatch.setattr(timezone, "now", lambda: aware)
        return aware

    return _freeze


def _image_bytes(fmt: str = "JPEG", size=(1600, 1200), color=(200, 30, 30)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, fmt)
    return buffer.getvalue()


@pytest.fixture
def make_image_file():
    def _make(name: str = "photo.jpg", fmt: str = "JPEG", size=(1600, 1200), color=(200, 30, 30)):
        content_type = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}.get(fmt, "")
        return SimpleUploadedFile(name, _image_bytes(fmt, size, color), content_type=content_type)

    return _make


@pytest.fixture
def make_heic_file():
    """HEIC upload, or skip if this pillow-heif build can't encode HEIC."""

    def _make(name: str = "iphone.heic"):
        import pillow_heif

        buffer = io.BytesIO()
        try:
            pillow_heif.from_pillow(Image.new("RGB", (1200, 900), (20, 120, 200))).save(
                buffer, format="HEIF", quality=60
            )
        except Exception as exc:  # pragma: no cover - depends on the wheel's encoder
            pytest.skip(f"pillow-heif can't encode HEIC here: {exc}")
        return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/heic")

    return _make


@pytest.fixture
def make_oversized_file():
    """A valid PNG larger than 5 MB (random noise doesn't compress)."""

    def _make(name: str = "huge.png"):
        image = Image.frombytes("RGB", (1800, 1200), os.urandom(1800 * 1200 * 3))
        buffer = io.BytesIO()
        image.save(buffer, "PNG")
        data = buffer.getvalue()
        assert len(data) > 5 * 1024 * 1024
        return SimpleUploadedFile(name, data, content_type="image/png")

    return _make
