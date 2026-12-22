"""Client page theme markup (US4; FR-212–FR-216; contracts/public-routes.md § Theme;
research.md §12). Browser behavior (first paint, toggle, persistence) is a manual quickstart step.
"""

from datetime import timedelta
from html.parser import HTMLParser
from pathlib import Path

import pytest
from django.conf import settings
from django.utils import timezone

from links.ratelimit import FAILURE_LIMIT

pytestmark = pytest.mark.django_db

THEME_JS = Path(settings.BASE_DIR) / "static" / "public" / "theme.js"
INLINE_SCRIPT_BUDGET = 200  # bytes (plan.md performance goals)
THEME_JS_BUDGET = 1536  # 1.5 KB


class _Head(HTMLParser):
    """Collects the elements the theme contract cares about, in document order."""

    def __init__(self):
        super().__init__()
        self.events: list[tuple[str, dict, str]] = []  # (tag, attrs, inline text)
        self._script: dict | None = None
        self._text: list[str] = []
        self._button: dict | None = None
        self._button_text: list[str] = []
        self._hidden_depth = 0
        self.button_svg_hidden = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script":
            self._script, self._text = attrs, []
            return
        if tag == "button" and "data-theme-toggle" in attrs:
            self._button, self._button_text = attrs, []
        elif self._button is not None:
            if tag == "svg":
                self.button_svg_hidden = attrs.get("aria-hidden") == "true"
            if tag == "span" and "visually-hidden" in (attrs.get("class") or "").split():
                self._hidden_depth += 1
        self.events.append((tag, attrs, ""))

    def handle_data(self, data):
        if self._script is not None:
            self._text.append(data)
        if self._button is not None and self._hidden_depth:
            self._button_text.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self._script is not None:
            self.events.append(("script", self._script, "".join(self._text)))
            self._script = None
        elif tag == "span" and self._hidden_depth:
            self._hidden_depth -= 1
        elif tag == "button" and self._button is not None:
            self.button_label = "".join(self._button_text).strip()
            self.button = self._button
            self._button = None


def _parse(response) -> _Head:
    parser = _Head()
    parser.feed(response.content.decode())
    return parser


def _ok(client, make_product, make_link):
    return client.get(make_link(items=[(make_product(), "10")]).public_path)


def _gone(client, make_product, make_link):
    link = make_link(items=[(make_product(), "0")], expires_on=timezone.localdate() - timedelta(days=1))
    return client.get(link.public_path)


def _not_found(client, make_product, make_link):
    return client.get("/c/zzzzzzzz/")


def _too_many(client, make_product, make_link):
    ip = "203.0.113.77"
    for _ in range(FAILURE_LIMIT):
        client.get("/c/zzzzzzzz/", REMOTE_ADDR=ip)
    return client.get("/c/zzzzzzzz/", REMOTE_ADDR=ip)


PAGES = pytest.mark.parametrize(
    ("page", "status"),
    [(_ok, 200), (_gone, 410), (_not_found, 404), (_too_many, 429)],
    ids=["catalog", "gone", "not-found", "too-many"],
)


@PAGES
def test_color_scheme_meta(client, make_product, make_link, page, status):
    response = page(client, make_product, make_link)
    assert response.status_code == status
    metas = [attrs for tag, attrs, _ in _parse(response).events if tag == "meta"]
    assert {"name": "color-scheme", "content": "light dark"} in metas


@PAGES
def test_inline_theme_script_runs_before_the_stylesheet(client, make_product, make_link, page, status):
    events = _parse(page(client, make_product, make_link)).events
    stylesheet = next(
        i for i, (tag, attrs, _) in enumerate(events) if tag == "link" and attrs.get("rel") == "stylesheet"
    )
    inline = [(i, attrs, text) for i, (tag, attrs, text) in enumerate(events) if tag == "script" and "src" not in attrs]

    assert len(inline) == 1
    index, attrs, text = inline[0]
    assert index < stylesheet
    assert "defer" not in attrs and "async" not in attrs
    assert "catalog-theme" in text and "localStorage" in text
    assert "try" in text and "catch" in text
    assert '"light"' in text and '"dark"' in text
    assert "dataset.theme" in text
    assert len(text.strip().encode()) < INLINE_SCRIPT_BUDGET


@PAGES
def test_toggle_button_is_hidden_until_js_and_labelled(client, make_product, make_link, page, status):
    parsed = _parse(page(client, make_product, make_link))
    button = parsed.button

    assert button["type"] == "button"
    assert "hidden" in button
    assert button["aria-pressed"] in {"true", "false"}
    assert parsed.button_label == "Modo oscuro"
    assert parsed.button_svg_hidden


@PAGES
def test_theme_js_is_loaded_deferred(client, make_product, make_link, page, status):
    events = _parse(page(client, make_product, make_link)).events
    external = [attrs for tag, attrs, _ in events if tag == "script" and "src" in attrs]

    assert len(external) == 1
    assert external[0]["src"].endswith("public/theme.js")
    assert "defer" in external[0]


@PAGES
def test_headers_unchanged_and_no_cookie(client, make_product, make_link, page, status):
    response = page(client, make_product, make_link)
    assert response["Cache-Control"] == "no-store"
    assert response["X-Robots-Tag"] == "noindex, nofollow"
    assert response["Referrer-Policy"] == "no-referrer"
    assert not response.cookies
    assert "Set-Cookie" not in response.headers


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_public_route_stays_read_only(csrf_client, make_product, make_link, method):
    link = make_link(items=[(make_product(), "0")])
    assert getattr(csrf_client, method)(link.public_path).status_code == 405


def test_theme_js_budget_and_no_network_or_cookies():
    source = THEME_JS.read_text()
    assert len(source.encode()) < THEME_JS_BUDGET
    assert "catalog-theme" in source
    assert "aria-pressed" in source
    assert "prefers-color-scheme: dark" in source
    for forbidden in ("fetch(", "XMLHttpRequest", "document.cookie", "sendBeacon", "import "):
        assert forbidden not in source
