"""Failed-lookup limiter (FR-005, research.md §7, contracts/public-routes.md)."""

from datetime import timedelta
from typing import cast

import pytest
from django.http import HttpRequest
from django.utils import timezone

from links.ratelimit import FAILURE_LIMIT, client_ip

pytestmark = pytest.mark.django_db

IP = "203.0.113.50"


def _fail(client, times: int, ip: str = IP):
    return [client.get("/c/zzzzzzzz/", REMOTE_ADDR=ip).status_code for _ in range(times)]


def test_limit_is_twenty(client):
    assert FAILURE_LIMIT == 20
    assert set(_fail(client, 20)) == {404}
    response = client.get("/c/zzzzzzzz/", REMOTE_ADDR=IP)
    assert response.status_code == 429
    assert int(response["Retry-After"]) > 0
    assert response["Cache-Control"] == "no-store"


def test_valid_links_still_open_from_a_blocked_ip(client, make_product, make_link):
    good = make_link(items=[(make_product(), "0")])
    expired = make_link(items=[(make_product(), "0")], expires_on=timezone.localdate() - timedelta(days=1))
    _fail(client, 25)
    assert client.get(good.public_path, REMOTE_ADDR=IP).status_code == 200
    assert client.get(expired.public_path, REMOTE_ADDR=IP).status_code == 410
    assert client.get(f"/c/{good.code}/", REMOTE_ADDR=IP).status_code == 301


def test_valid_links_redirects_and_410s_never_count(client, make_product, make_link):
    good = make_link(items=[(make_product(), "0")])
    off = make_link(items=[(make_product(), "0")], is_active=False)
    for _ in range(30):
        client.get(good.public_path, REMOTE_ADDR=IP)
        client.get(f"/c/{good.code}/", REMOTE_ADDR=IP)
        client.get(off.public_path, REMOTE_ADDR=IP)
    assert client.get("/c/zzzzzzzz/", REMOTE_ADDR=IP).status_code == 404


def test_other_ips_are_unaffected(client):
    _fail(client, 21)
    assert client.get("/c/zzzzzzzz/", REMOTE_ADDR="198.51.100.9").status_code == 404


def test_forwarded_for_is_used_with_one_trusted_hop(client, settings):
    settings.TRUSTED_PROXY_HOPS = 1
    proxy = "10.0.0.1"
    for _ in range(21):
        last = client.get(
            "/c/zzzzzzzz/", REMOTE_ADDR=proxy, HTTP_X_FORWARDED_FOR="spoofed, 203.0.113.77"
        )
    assert last.status_code == 429
    # A different real client behind the same proxy isn't blocked.
    other = client.get("/c/zzzzzzzz/", REMOTE_ADDR=proxy, HTTP_X_FORWARDED_FOR="203.0.113.88")
    assert other.status_code == 404


class _Request:
    def __init__(self, remote, forwarded=""):
        self.META = {"REMOTE_ADDR": remote, "HTTP_X_FORWARDED_FOR": forwarded}


@pytest.mark.parametrize(
    ("hops", "remote", "forwarded", "expected"),
    [
        (0, "1.1.1.1", "9.9.9.9", "1.1.1.1"),  # header ignored without trusted proxies
        (1, "10.0.0.1", "9.9.9.9", "9.9.9.9"),
        (1, "10.0.0.1", "6.6.6.6, 9.9.9.9", "9.9.9.9"),  # client-supplied entry ignored
        (2, "10.0.0.2", "9.9.9.9, 10.0.0.1", "9.9.9.9"),
        (2, "10.0.0.2", "", "10.0.0.2"),  # header missing → fall back to REMOTE_ADDR
    ],
)
def test_client_ip(settings, hops, remote, forwarded, expected):
    settings.TRUSTED_PROXY_HOPS = hops
    assert client_ip(cast(HttpRequest, _Request(remote, forwarded))) == expected
