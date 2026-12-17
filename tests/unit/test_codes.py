import pytest

from links.codes import ALPHABET, CODE_LENGTH, client_name_slug, generate_code


def test_alphabet_has_no_ambiguous_characters():
    assert ALPHABET == "abcdefghjkmnpqrstuvwxyz23456789"
    for char in "0o1li":
        assert char not in ALPHABET


def test_generated_codes_use_only_the_alphabet():
    for _ in range(500):
        code = generate_code()
        assert len(code) == CODE_LENGTH == 8
        assert set(code) <= set(ALPHABET)


def test_generated_codes_are_not_repeated():
    assert len({generate_code() for _ in range(500)}) == 500


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("Zapatería Núñez", "zapateria-nunez"),
        ("López & Hijos S.R.L.", "lopez-hijos-s-r-l"),
        ("  Calzados   del_Sur  ", "calzados-del-sur"),
        ("ACME 2000", "acme-2000"),
        ("¡¿!?", ""),
        ("", ""),
    ],
)
def test_client_name_slug(label, expected):
    assert client_name_slug(label) == expected


def test_long_labels_are_cut_at_a_hyphen():
    label = "Distribuidora Mayorista de Calzado y Marroquinería Argentina del Norte"
    slug = client_name_slug(label)
    assert len(slug) <= 50
    assert not slug.endswith("-")
    assert slug == "distribuidora-mayorista-de-calzado-y-marroquineria"


def test_long_label_without_hyphens_is_hard_cut():
    slug = client_name_slug("a" * 80)
    assert slug == "a" * 50
