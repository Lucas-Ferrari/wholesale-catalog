"""
Every URL served to the public is read-only and private (constitution IV).

Walks the URLconf, so a new route is checked automatically.
"""

from collections.abc import Iterator

import pytest
from django.urls import URLPattern, URLResolver, get_resolver

from catalog.models import ProductImage
from links.http import NO_STORE, REFERRER, ROBOTS

pytestmark = pytest.mark.django_db

# The only views allowed to be cached, with their exact Cache-Control. Content-hashed filenames
# make this safe; do not add pages here (they would serve stale prices).
CACHEABLE = {"rendition": "public, max-age=31536000, immutable"}

HOW_TO_FIX = "Decorate the view with @links.http.public_response (no other arguments)."


def _public_patterns(patterns=None) -> Iterator[URLPattern]:
    for entry in get_resolver().url_patterns if patterns is None else patterns:
        if isinstance(entry, URLResolver):
            if entry.namespace != "admin":  # the admin requires a staff session
                yield from _public_patterns(entry.url_patterns)
        else:
            yield entry


PATTERNS = list(_public_patterns())


@pytest.fixture
def sample_url(make_product, make_link, make_image_file, tmp_media):
    """A URL that answers 200 for each public route name."""

    def _url(name: str) -> str:
        if name == "link_detail":
            return make_link(items=[(make_product(), "10")]).public_path
        if name == "rendition":
            image = ProductImage.objects.create(product=make_product(), original=make_image_file())
            return f"/media/r/{image.rendition_480_filename}"
        if name == "healthz":
            return "/healthz"
        pytest.fail(
            f"New public route {name!r}: add a URL that answers 200 for it to `sample_url` in "
            f"tests/architecture/test_public_routes.py. {HOW_TO_FIX}"
        )

    return _url


def _assert_headers(response, cache_control: str) -> None:
    expected = {"Cache-Control": cache_control, "X-Robots-Tag": ROBOTS, "Referrer-Policy": REFERRER}
    actual = {header: response.headers.get(header) for header in expected}
    assert actual == expected, f"Wrong public headers. {HOW_TO_FIX}"


@pytest.mark.parametrize("pattern", PATTERNS, ids=str)
def test_view_uses_public_response(pattern):
    # public_response applies require_safe itself, so the marker proves both.
    cache_control = getattr(pattern.callback, "public_cache_control", None)
    assert cache_control is not None, f"{pattern} is public but unprotected. {HOW_TO_FIX}"
    assert cache_control == CACHEABLE.get(pattern.name, NO_STORE), (
        f"{pattern} sends Cache-Control {cache_control!r}. {HOW_TO_FIX}"
    )


@pytest.mark.parametrize("pattern", PATTERNS, ids=str)
def test_get_sends_private_headers(client, sample_url, pattern):
    response = client.get(sample_url(pattern.name))
    assert response.status_code == 200
    _assert_headers(response, CACHEABLE.get(pattern.name, NO_STORE))


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
@pytest.mark.parametrize("pattern", PATTERNS, ids=str)
def test_write_methods_get_405(client, sample_url, pattern, method):
    response = getattr(client, method)(sample_url(pattern.name))
    assert response.status_code == 405, f"{method.upper()} must be refused. {HOW_TO_FIX}"
    _assert_headers(response, NO_STORE)


def test_not_found_page_sends_private_headers(client):
    response = client.get("/no-such-page")
    assert response.status_code == 404
    _assert_headers(response, NO_STORE)
