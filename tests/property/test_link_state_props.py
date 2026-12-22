"""
Properties of link access state (spec FR-005, FR-009, FR-012, FR-013; data-model.md).

State is decided by `ClientLink.state`; "not found" and the public outcome are decided by
`links.views.link_detail`. Product status never changes a link's access, only how cards show.
The oracle below restates the spec on purpose: don't replace it with a call to production code.
"""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest import mock
from zoneinfo import ZoneInfo

from django.contrib import admin
from django.test import RequestFactory
from django.utils import timezone
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from hypothesis.extra.django import TestCase

from catalog.models import Factory, Product
from links.admin import StateFilter
from links.codes import ALPHABET, CODE_LENGTH
from links.models import ClientLink, LinkItem

ART = ZoneInfo("America/Argentina/Buenos_Aires")
FIX = (
    "Fix the state logic (ClientLink.state / links.views.link_detail) to match "
    "specs/001-wholesale-catalog-mvp/spec.md; don't change this oracle."
)

# Any instant, in UTC, so the Argentina/UTC day boundary is exercised.
instants = st.datetimes(min_value=datetime(2000, 1, 1), max_value=datetime(2100, 1, 1), timezones=st.just(UTC))
# Expiry relative to the Argentine "today": concentrated around the boundary, plus far values.
expiry_offsets = st.one_of(st.none(), st.integers(-2, 2), st.integers(-3000, 3000))
statuses = st.lists(st.sampled_from(Product.Status.values), min_size=1, max_size=4)

db_settings = settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])


def _expiry(now: datetime, offset: int | None) -> date | None:
    return None if offset is None else now.astimezone(ART).date() + timedelta(days=offset)


def expected_state(is_active: bool, offset: int | None) -> str:
    if not is_active:
        return "deactivated"
    if offset is not None and offset < 0:  # the expiry day itself is still open
        return "expired"
    return "active"


@given(now=instants, is_active=st.booleans(), offset=expiry_offsets)
def test_every_combination_has_exactly_the_spec_state(now, is_active, offset):
    link = ClientLink(client_label="Cliente", is_active=is_active, expires_on=_expiry(now, offset))
    with mock.patch.object(timezone, "now", return_value=now):
        state = link.state
    assert state in ClientLink.State.values, f"unknown state {state!r}. {FIX}"
    assert state == expected_state(is_active, offset), f"got {state!r} at {now}. {FIX}"


class LinkAccessProperties(TestCase):
    """hypothesis.extra.django.TestCase rolls the database back after every example."""

    def _make(self, is_active, expires_on, product_statuses):
        link = ClientLink.objects.create(client_label="Zapatería Núñez", is_active=is_active, expires_on=expires_on)
        for position, status in enumerate(product_statuses):
            product = Product.objects.create(
                name=f"Modelo {position}",
                factory=Factory.objects.get_or_create(name_key="fábrica", defaults={"name": "Fábrica"})[0],
                base_price=Decimal("100.00"),
                status=status,
            )
            LinkItem.objects.create(link=link, product=product, position=position)
        return link

    @db_settings
    @given(
        now=instants,
        is_active=st.booleans(),
        offset=expiry_offsets,
        product_statuses=statuses,
        canonical=st.booleans(),
    )
    def test_public_outcome(self, now, is_active, offset, product_statuses, canonical):
        with mock.patch.object(timezone, "now", return_value=now):
            link = self._make(is_active, _expiry(now, offset), product_statuses)
            path = link.public_path if canonical else f"/c/otro-nombre-{link.code}/"
            response = self.client.get(path)

        if not canonical:
            assert response.status_code == 301, f"expected 301, got {response.status_code}. {FIX}"
            assert response["Location"] == link.public_path, f"wrong redirect target. {FIX}"
            return
        state = expected_state(is_active, offset)
        wanted = 200 if state == "active" else 410
        assert response.status_code == wanted, f"{state} link gave {response.status_code}. {FIX}"
        if state != "active":
            assert b"Modelo" not in response.content, f"a {state} link leaked products. {FIX}"
            return

        cards = response.context["cards"]
        # Available first, then unavailable, each group in the admin's order (FR-012).
        wanted_order = sorted(range(len(product_statuses)), key=lambda i: (product_statuses[i] != "active", i))
        assert [card.position for card in cards] == wanted_order, f"wrong card order. {FIX}"
        assert [card.is_available for card in cards] == [product_statuses[i] == "active" for i in wanted_order], (
            f"wrong availability. {FIX}"
        )
        unavailable = sum(status != "active" for status in product_statuses)
        shown = response.content.decode().count("No disponible")
        assert shown == unavailable, f"{shown} 'No disponible' labels, wanted {unavailable}. {FIX}"

    @db_settings
    @given(
        is_active=st.booleans(),
        offset=expiry_offsets,
        code=st.text(alphabet=ALPHABET, min_size=CODE_LENGTH, max_size=CODE_LENGTH),
    )
    def test_unknown_code_is_not_found(self, is_active, offset, code):
        link = self._make(is_active, _expiry(timezone.now(), offset), ["active"])
        if code == link.code:
            return
        response = self.client.get(f"/c/zapateria-nunez-{code}/")
        assert response.status_code == 404, f"unknown code gave {response.status_code}. {FIX}"
        assert b"Modelo" not in response.content, f"not-found page leaked products. {FIX}"

    @db_settings
    @given(now=instants, is_active=st.booleans(), offset=expiry_offsets)
    def test_admin_filter_puts_each_link_in_exactly_its_state(self, now, is_active, offset):
        with mock.patch.object(timezone, "now", return_value=now):
            link = self._make(is_active, _expiry(now, offset), [])
            model_admin = admin.site._registry[ClientLink]
            request = RequestFactory().get("/admin/links/clientlink/")
            matching = [
                state
                for state in ClientLink.State.values
                if StateFilter(request, {"estado": [state]}, ClientLink, model_admin)
                .queryset(request, ClientLink.objects.all())
                .filter(pk=link.pk)
                .exists()
            ]
        assert matching == [expected_state(is_active, offset)], (
            f"admin filter matched {matching}; make links.admin.StateFilter agree with ClientLink.state."
        )
