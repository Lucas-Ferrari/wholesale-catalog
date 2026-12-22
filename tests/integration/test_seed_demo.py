"""The demo data must cover both catalog layouts (specs/005-grouped-client-view)."""

import pytest
from django.core.management import call_command

from links.models import ClientLink

pytestmark = pytest.mark.django_db


def test_seed_demo_creates_a_grouped_link_and_a_single_group_link(client, tmp_media, capsys):
    call_command("seed_demo")
    output = capsys.readouterr().out
    links = {link.client_label: link for link in ClientLink.objects.all()}

    grouped = client.get(links["Cliente Demo"].public_path).content.decode()
    single = client.get(links["Cliente Demo Una Línea"].public_path).content.decode()

    assert grouped.count('class="group-card ') >= 8
    assert "Andes Calzados · Urbanas" in grouped
    assert 'class="group-card' not in single
    assert "Runner Pro" in single
    assert all(link.public_path in output for link in links.values())
