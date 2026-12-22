"""FR-005 URL resolution (contracts/public-routes.md)."""

import pytest

pytestmark = pytest.mark.django_db


@pytest.fixture
def link(make_product, make_link):
    return make_link(items=[(make_product(), "0")], client_label="Zapatería Núñez")


def test_canonical_url_renders(client, link):
    assert link.public_path == f"/c/zapateria-nunez-{link.code}/"
    assert client.get(link.public_path).status_code == 200


@pytest.mark.parametrize("name", ["zapateria", "otro-nombre", "zapateria-nunez-srl"])
def test_wrong_name_redirects_permanently(client, link, name):
    response = client.get(f"/c/{name}-{link.code}/")
    assert response.status_code == 301
    assert response["Location"] == link.public_path


def test_code_only_redirects_to_canonical(client, link):
    response = client.get(f"/c/{link.code}/")
    assert response.status_code == 301
    assert response["Location"] == link.public_path


def test_old_url_redirects_after_rename(client, link):
    old_path = link.public_path
    link.client_label = "Zapatería Núñez SRL"
    link.save()
    response = client.get(old_path)
    assert response.status_code == 301
    assert response["Location"] == f"/c/zapateria-nunez-srl-{link.code}/"


def test_symbols_only_label_uses_code_only_path(client, make_product, make_link):
    link = make_link(items=[(make_product(), "0")], client_label="¡¿!?")
    assert link.public_path == f"/c/{link.code}/"
    assert client.get(link.public_path).status_code == 200


def test_missing_trailing_slash_redirects(client, link):
    response = client.get(link.public_path.rstrip("/"))
    assert response.status_code == 301
    assert response["Location"] == link.public_path


def test_redirect_to_unavailable_link_then_410(client, link):
    link.is_active = False
    link.save()
    response = client.get(f"/c/{link.code}/", follow=True)
    assert response.redirect_chain[0][1] == 301
    assert response.status_code == 410


@pytest.mark.parametrize("name", ["", "otro-nombre-"])
def test_redirect_keeps_the_query_string(client, link, name):
    query = "?marca=F%C3%A1brica+Sur&linea=Ni%C3%B1o"
    response = client.get(f"/c/{name}{link.code}/{query}")
    assert response.status_code == 301
    assert response["Location"] == link.public_path + query
