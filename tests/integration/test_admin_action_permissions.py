"""Changelist actions need the change permission (review fix).

Every custom action is declared with `permissions=["change"]`, so Django drops it from
`get_actions()` for a staff user who can only view, and a forged POST runs nothing.
"""

import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse

from catalog.models import Product
from links.models import ClientLink

pytestmark = pytest.mark.django_db

PRODUCT_CHANGELIST = reverse("admin:catalog_product_changelist")
LINK_CHANGELIST = reverse("admin:links_clientlink_changelist")
PRODUCT_ACTIONS = [
    "pause_products",
    "reactivate_products",
    "soft_delete_products",
    "restore_products",
    "assign_factory",
]
LINK_ACTIONS = ["deactivate_links", "reactivate_links"]


def _staff(django_user_model, username: str, *codenames: str):
    user = django_user_model.objects.create_user(username, password="x", is_staff=True)
    user.user_permissions.set(Permission.objects.filter(codename__in=codenames))
    return user


@pytest.fixture
def viewer(client, django_user_model):
    client.force_login(_staff(django_user_model, "solo-ver", "view_product", "view_clientlink", "view_factory"))
    return client


@pytest.fixture
def editor(client, django_user_model):
    client.force_login(_staff(django_user_model, "editor", "view_product", "change_product", "change_clientlink"))
    return client


def _offered_actions(response) -> set[str]:
    action_form = response.context.get("action_form")
    if action_form is None:
        return set()
    return {value for value, _ in action_form.fields["action"].choices if value}


def test_view_only_staff_is_offered_no_product_actions(viewer, make_product):
    make_product()
    response = viewer.get(PRODUCT_CHANGELIST)
    assert response.status_code == 200
    assert _offered_actions(response).isdisjoint(PRODUCT_ACTIONS)


def test_view_only_staff_is_offered_no_link_actions(viewer, make_link):
    make_link()
    response = viewer.get(LINK_CHANGELIST)
    assert response.status_code == 200
    assert _offered_actions(response).isdisjoint(LINK_ACTIONS)


def test_change_permission_offers_the_actions(editor, make_product, make_link):
    make_product()
    make_link()
    assert set(PRODUCT_ACTIONS) <= _offered_actions(editor.get(PRODUCT_CHANGELIST))
    assert set(LINK_ACTIONS) <= _offered_actions(editor.get(LINK_CHANGELIST))


@pytest.mark.parametrize("action", ["pause_products", "soft_delete_products"])
def test_view_only_staff_cannot_post_status_actions(viewer, make_product, action):
    product = make_product()
    viewer.post(PRODUCT_CHANGELIST, {"action": action, "index": "0", "_selected_action": [product.pk]})
    product.refresh_from_db()
    assert product.status == Product.Status.ACTIVE


def test_view_only_staff_cannot_post_restore(viewer, make_product):
    product = make_product(status=Product.Status.DELETED)
    # Deleted products are only in the changelist under the "Eliminados" filter.
    viewer.post(
        f"{PRODUCT_CHANGELIST}?estado=deleted",
        {"action": "restore_products", "index": "0", "_selected_action": [product.pk]},
    )
    product.refresh_from_db()
    assert product.status == Product.Status.DELETED


def test_view_only_staff_cannot_reactivate(viewer, make_product):
    product = make_product(status=Product.Status.PAUSED)
    viewer.post(PRODUCT_CHANGELIST, {"action": "reactivate_products", "index": "0", "_selected_action": [product.pk]})
    product.refresh_from_db()
    assert product.status == Product.Status.PAUSED


def test_view_only_staff_cannot_post_assign_factory(viewer, make_product, make_factory):
    product = make_product(factory=make_factory("Calzados Sur"))
    pampa = make_factory("Pampa")

    # Both the actions-bar POST and a forged confirmation POST are ignored.
    first = viewer.post(
        PRODUCT_CHANGELIST, {"action": "assign_factory", "index": "0", "_selected_action": [product.pk]}
    )
    viewer.post(
        PRODUCT_CHANGELIST,
        {"action": "assign_factory", "post": "yes", "_selected_action": [product.pk], "factory": pampa.pk},
    )

    assert "admin/catalog/product/assign_factory.html" not in [t.name for t in first.templates]
    product.refresh_from_db()
    assert product.factory.name == "Calzados Sur"


@pytest.mark.parametrize("action", LINK_ACTIONS)
def test_view_only_staff_cannot_post_link_actions(viewer, make_link, action):
    link = make_link(is_active=action == "deactivate_links")
    viewer.post(LINK_CHANGELIST, {"action": action, "index": "0", "_selected_action": [link.pk]})
    link.refresh_from_db()
    assert link.is_active is (action == "deactivate_links")
    assert ClientLink.objects.count() == 1
