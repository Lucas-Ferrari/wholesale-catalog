"""US1 scenarios 1–2 and contracts/admin.md § Authentication."""

import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db

LOGIN_URL = reverse("admin:login")
INDEX_URL = reverse("admin:index")


@pytest.fixture
def staff_user(django_user_model):
    return django_user_model.objects.create_superuser("vendedor", password="clave-segura-123")


def _login(client, username, password, ip="203.0.113.10"):
    return client.post(
        LOGIN_URL,
        {"username": username, "password": password, "next": INDEX_URL},
        REMOTE_ADDR=ip,
    )


def test_valid_credentials_reach_the_admin_index(client, staff_user):
    response = _login(client, "vendedor", "clave-segura-123")
    assert response.status_code == 302
    assert response["Location"] == INDEX_URL
    assert client.get(INDEX_URL).status_code == 200


def test_invalid_credentials_show_an_error(client, staff_user):
    response = _login(client, "vendedor", "incorrecta")
    assert response.status_code == 200
    assert response.context["form"].errors
    assert client.get(INDEX_URL).status_code == 302  # still anonymous → redirected to login


def test_ten_failures_from_one_ip_lock_it_out_even_across_usernames(client, staff_user):
    for attempt in range(10):
        _login(client, f"usuario-{attempt}", "incorrecta")  # a different username each time
    response = _login(client, "vendedor", "clave-segura-123")  # correct credentials, same IP
    assert response.status_code == 429


def test_lockout_is_per_ip(client, staff_user):
    for attempt in range(10):
        _login(client, f"usuario-{attempt}", "incorrecta", ip="203.0.113.10")
    response = _login(client, "vendedor", "clave-segura-123", ip="198.51.100.7")
    assert response.status_code == 302


@pytest.mark.parametrize("path", ["/admin/auth/user/", "/admin/auth/user/add/", "/admin/auth/group/"])
def test_user_management_screens_are_not_available(admin_client, path):
    # Raw paths: the URL names don't exist because User and Group aren't registered.
    assert admin_client.get(path).status_code == 404
