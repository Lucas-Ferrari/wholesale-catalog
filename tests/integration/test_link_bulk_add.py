"""Feature 004 (specs/004-bulk-add-by-brand): add by brand or line, and links with 400+ products."""

from decimal import Decimal
from html.parser import HTMLParser

import pytest
from django.contrib.messages import get_messages
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from catalog.models import Factory, Product
from links.models import ClientLink, LinkItem

pytestmark = pytest.mark.django_db

ADD = reverse("admin:links_clientlink_add")


def _change_url(link):
    return reverse("admin:links_clientlink_change", args=[link.pk])


class _FormFields(HTMLParser):
    """The fields a browser would submit from the admin change form."""

    def __init__(self):
        super().__init__()
        self.data: dict[str, list[str]] = {}
        self._in_form = False
        self._select: str | None = None
        self._first_option: str | None = None
        self._selected = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form" and a.get("id") == "clientlink_form":
            self._in_form = True
        if not self._in_form:
            return
        name = a.get("name")
        if tag == "input" and name and a.get("type") not in {"submit", "button", "file"}:
            if a.get("type") not in {"checkbox", "radio"} or "checked" in a:
                self.data.setdefault(name, []).append(a.get("value") or ("on" if a.get("type") == "checkbox" else ""))
        elif tag == "select" and name:
            self._select, self._selected, self._first_option = name, False, None
        elif tag == "option" and self._select:
            if self._first_option is None:
                self._first_option = a.get("value") or ""
            if "selected" in a:
                self._selected = True
                self.data.setdefault(self._select, []).append(a.get("value") or "")

    def handle_endtag(self, tag):
        if tag == "form":
            self._in_form = False
        elif tag == "select" and self._select:
            if not self._selected:
                self.data.setdefault(self._select, []).append(self._first_option or "")
            self._select = None


def _browser_fields(client, url) -> dict[str, list[str]]:
    response = client.get(url)
    assert response.status_code == 200
    parser = _FormFields()
    parser.feed(response.content.decode())
    assert "items-TOTAL_FORMS" in parser.data
    return parser.data


def _empty_add_data(**overrides):
    data = {
        "client_label": "Cliente de Prueba",
        "expires_on": "",
        "is_active": "on",
        "items-TOTAL_FORMS": "0",
        "items-INITIAL_FORMS": "0",
        "items-MIN_NUM_FORMS": "0",
        "items-MAX_NUM_FORMS": "1000",
    }
    data.update(overrides)
    return data


def _factory_id(name: str) -> str:
    return str(Factory.objects.get(name=name).pk)


@pytest.fixture
def big_link(make_factory):
    factory = make_factory("Marca Grande")
    products = Product.objects.bulk_create(
        Product(name=f"Modelo {n:03d}", factory=factory, base_price=Decimal("100.00")) for n in range(430)
    )
    link = ClientLink.objects.create(client_label="Cliente de Prueba")
    LinkItem.objects.bulk_create(LinkItem(link=link, product=p, position=n) for n, p in enumerate(products))
    return link


# --- Large links (US2) ------------------------------------------------------------------------


@pytest.mark.parametrize("query", ["", "?items-page=9"])
def test_large_link_can_be_opened_and_saved_as_is(admin_client, big_link, query):
    url = _change_url(big_link) + query
    response = admin_client.post(url, _browser_fields(admin_client, url))
    assert response.status_code == 302
    assert big_link.items.count() == 430


def test_large_link_page_does_not_grow_with_the_link(admin_client, big_link):
    with CaptureQueriesContext(connection) as queries:
        data = _browser_fields(admin_client, _change_url(big_link))
    assert data["items-INITIAL_FORMS"] == ["50"]
    assert len(queries) < 150


def test_large_link_edit_and_delete_on_the_last_page(admin_client, big_link):
    url = _change_url(big_link) + "?items-page=9"
    data = _browser_fields(admin_client, url)
    edited, removed = data["items-0-id"][0], data["items-1-id"][0]
    data["items-0-discount_pct"] = ["33"]
    data["items-1-DELETE"] = ["on"]
    assert admin_client.post(url, data).status_code == 302
    assert LinkItem.objects.get(pk=edited).discount_pct == Decimal("33")
    assert not LinkItem.objects.filter(pk=removed).exists()
    assert big_link.items.count() == 429


def test_inline_pages_load_the_whole_page(admin_client, big_link):
    """An htmx row swap would leave the management form stale (plan.md § Page switching)."""
    html = admin_client.get(_change_url(big_link)).content.decode()
    assert "window.location.search" in html
    assert 'name="items-page"' in html


def test_a_new_row_cannot_duplicate_a_product_on_another_page(admin_client, big_link):
    url = _change_url(big_link)
    data = _browser_fields(admin_client, url)
    on_last_page = big_link.items.get(position=429).product_id
    total = int(data["items-TOTAL_FORMS"][0])
    new = total - 1  # the extra empty row
    data[f"items-{new}-product"] = [str(on_last_page)]
    data[f"items-{new}-discount_pct"] = ["10"]
    response = admin_client.post(url, data)
    assert response.status_code == 200
    assert "Este producto ya está en el link." in response.content.decode()
    assert big_link.items.count() == 430


def test_every_row_of_a_page_can_be_removed(admin_client, big_link):
    url = _change_url(big_link)
    data = _browser_fields(admin_client, url)
    for n in range(50):
        data[f"items-{n}-DELETE"] = ["on"]
    assert admin_client.post(url, data).status_code == 302
    assert big_link.items.count() == 380


# --- Add by brand or line (US1) ---------------------------------------------------------------


@pytest.fixture
def catalog(make_product, make_factory):
    return {
        "a1": make_product(name="A1", factory=make_factory("Marca A"), category="Botas"),
        "a2": make_product(name="A2", factory=make_factory("Marca A")),
        "a_paused": make_product(name="A3", factory=make_factory("Marca A"), status=Product.Status.PAUSED),
        "a_deleted": make_product(name="A4", factory=make_factory("Marca A"), status=Product.Status.DELETED),
        "b_boot": make_product(name="B1", factory=make_factory("Marca B"), category="Botas"),
        "b_other": make_product(name="B2", factory=make_factory("Marca B"), category="Sandalias"),
    }


def _items(link) -> dict[str, Decimal]:
    return {item.product.name: item.discount_pct for item in link.items.select_related("product")}


def _messages(response) -> str:
    return " ".join(str(message) for message in get_messages(response.wsgi_request))


def test_new_link_from_a_brand_adds_only_active_products(admin_client, catalog):
    response = admin_client.post(ADD, _empty_add_data(add_factories=[_factory_id("Marca A")], add_discount_pct="12.5"))
    assert response.status_code == 302
    assert _items(ClientLink.objects.get()) == {"A1": Decimal("12.50"), "A2": Decimal("12.50")}
    assert "2 producto(s) agregados" in _messages(response)


def test_new_link_from_a_line_with_the_default_discount(admin_client, catalog):
    assert admin_client.post(ADD, _empty_add_data(add_categories=["Botas"])).status_code == 302
    assert _items(ClientLink.objects.get()) == {"A1": Decimal("0"), "B1": Decimal("0")}


def test_brand_and_line_are_combined_without_duplicates(admin_client, catalog):
    data = _empty_add_data(add_factories=[_factory_id("Marca A")], add_categories=["Botas"])
    assert admin_client.post(ADD, data).status_code == 302
    assert sorted(_items(ClientLink.objects.get())) == ["A1", "A2", "B1"]


def test_products_already_in_the_link_are_left_untouched(admin_client, catalog, make_link):
    link = make_link(items=[(catalog["a1"], "40")])
    original = link.items.get()
    url = _change_url(link)
    data = _browser_fields(admin_client, url)
    data["add_factories"] = [_factory_id("Marca A")]
    data["add_discount_pct"] = ["5"]
    response = admin_client.post(url, data)
    assert response.status_code == 302
    assert _items(link) == {"A1": Decimal("40"), "A2": Decimal("5")}
    assert link.items.get(product=catalog["a1"]).pk == original.pk
    assert link.items.get(product=catalog["a2"]).position > original.position
    assert "1 producto(s) agregados" in _messages(response)

    again = admin_client.post(url, {**_browser_fields(admin_client, url), "add_factories": [_factory_id("Marca A")]})
    assert "No se agregaron productos" in _messages(again)
    assert link.items.count() == 2


def test_a_row_added_by_hand_keeps_its_own_discount(admin_client, catalog):
    data = _empty_add_data(add_factories=[_factory_id("Marca A")], add_discount_pct="5")
    data.update(
        {
            "items-TOTAL_FORMS": "1",
            "items-0-product": str(catalog["a2"].pk),
            "items-0-discount_pct": "30",
            "items-0-position": "0",
        }
    )
    assert admin_client.post(ADD, data).status_code == 302
    assert _items(ClientLink.objects.get()) == {"A1": Decimal("5"), "A2": Decimal("30")}


def test_products_added_to_the_brand_later_are_not_added(admin_client, catalog, make_product, make_factory):
    admin_client.post(ADD, _empty_add_data(add_factories=[_factory_id("Marca A")]))
    make_product(name="A nuevo", factory=make_factory("Marca A"))
    assert ClientLink.objects.get().items.count() == 2


@pytest.mark.parametrize(
    ("discount", "message"),
    [
        ("-1", "El descuento debe estar entre 0% y 60%."),
        ("60.01", "El descuento debe estar entre 0% y 60%."),
        ("1.234", "Máximo 2 decimales."),
    ],
)
def test_invalid_bulk_discount_saves_nothing(admin_client, catalog, discount, message):
    response = admin_client.post(
        ADD, _empty_add_data(add_factories=[_factory_id("Marca A")], add_discount_pct=discount)
    )
    assert response.status_code == 200
    assert message in response.content.decode()
    assert not ClientLink.objects.exists()


def test_new_link_with_nothing_selected_is_still_rejected(admin_client, catalog):
    response = admin_client.post(ADD, _empty_add_data())
    assert "Agregá al menos un producto." in response.content.decode()
    assert not ClientLink.objects.exists()


def test_form_offers_brands_and_lines_with_active_products(admin_client, catalog, make_product, make_factory):
    make_product(factory=make_factory("Marca Pausada"), category="Oculta", status=Product.Status.PAUSED)
    response = admin_client.get(ADD)
    fields = response.context["adminform"].form.fields
    assert list(fields["add_factories"].choices) == [
        (_factory_id("Marca A"), "Marca A (2)"),
        (_factory_id("Marca B"), "Marca B (2)"),
    ]
    assert list(fields["add_categories"].choices) == [("Botas", "Botas (2)"), ("Sandalias", "Sandalias (1)")]
    assert "no se agregan solos" in response.content.decode()


def test_a_brand_of_400_products_is_added_in_one_save(admin_client, make_factory):
    factory = make_factory("Marca Grande")
    Product.objects.bulk_create(
        Product(name=f"Modelo {n:03d}", factory=factory, base_price=Decimal("100.00")) for n in range(430)
    )
    response = admin_client.post(ADD, _empty_add_data(add_factories=[str(factory.pk)], add_discount_pct="10"))
    assert response.status_code == 302
    assert LinkItem.objects.filter(discount_pct=Decimal("10")).count() == 430


def test_create_link_from_the_product_list_then_add_a_factory(admin_client, make_factory, make_product):
    """specs/002 create-link action and specs/004 bulk add with pagination, on the same link."""
    factory = make_factory("Marca Grande")
    picked = make_product(name="Suelto", factory=make_factory("Otra"))
    Product.objects.bulk_create(
        Product(name=f"Modelo {n:03d}", factory=factory, base_price=Decimal("100.00")) for n in range(120)
    )
    data = {"action": "create_link", "post": "yes", "_selected_action": [picked.pk]}
    data |= {"client_label": "Cliente", "discount_pct": "10", "expires_on": ""}
    response = admin_client.post(reverse("admin:catalog_product_changelist"), data)
    url = response.headers["Location"]

    response = admin_client.post(url, {**_browser_fields(admin_client, url), "add_factories": [str(factory.pk)]})

    assert response.status_code == 302
    link = ClientLink.objects.get()
    assert link.items.count() == 121
    assert link.items.get(product=picked).discount_pct == Decimal("10")
    assert admin_client.get(f"{url}?items-page=3").status_code == 200
