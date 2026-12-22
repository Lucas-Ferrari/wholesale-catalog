"""Theme tokens and WCAG 2.1 AA contrast of the client page (FR-215, SC-207; research.md §11, §14).

The pair table below mirrors research.md §14 row by row. Translucent colors are alpha-composited
over the background they really sit on before the contrast ratio is computed.
"""

import re
from pathlib import Path

import pytest
from django.conf import settings

CSS = (Path(settings.BASE_DIR) / "static" / "public" / "catalog.css").read_text()

DECLARATION = re.compile(r"(--[\w-]+|color-scheme)\s*:\s*([^;]+);")


def _declarations(block: str) -> dict[str, str]:
    return {name: " ".join(value.split()) for name, value in DECLARATION.findall(block)}


def _block(pattern: str) -> str:
    match = re.search(pattern, CSS, re.S | re.M)
    assert match, f"block not found: {pattern}"
    return match.group(1)


LIGHT = _declarations(_block(r"^:root\s*\{(.*?)\}"))
DARK_AUTO = _declarations(
    _block(r'@media\s*\(prefers-color-scheme:\s*dark\)\s*\{\s*:root:not\(\[data-theme="light"\]\)\s*\{(.*?)\}\s*\}')
)
DARK_CHOSEN = _declarations(_block(r':root\[data-theme="dark"\]\s*\{(.*?)\}'))
THEMES = {"light": LIGHT, "dark": DARK_CHOSEN}


# --- Color helpers ------------------------------------------------------------------------

HEX = re.compile(r"^#([0-9a-fA-F]{6})$")
RGB = re.compile(r"^rgb\(\s*(\d+)\s+(\d+)\s+(\d+)\s*(?:/\s*([\d.]+)\s*)?\)$")

RGBA = tuple[float, float, float, float]


def parse_color(value: str) -> RGBA:
    value = value.strip()
    if match := HEX.match(value):
        digits = match.group(1)
        return (int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16), 1.0)
    if match := RGB.match(value):
        r, g, b, a = match.groups()
        return (int(r), int(g), int(b), float(a) if a is not None else 1.0)
    raise ValueError(f"unsupported color: {value!r}")


def composite(top: RGBA, bottom: RGBA) -> RGBA:
    """Source-over compositing of `top` on an opaque `bottom`."""
    assert bottom[3] == 1.0, "composite onto an opaque color"
    alpha = top[3]
    r, g, b = (t * alpha + u * (1 - alpha) for t, u in zip(top[:3], bottom[:3], strict=True))
    return (r, g, b, 1.0)


def relative_luminance(color: RGBA) -> float:
    def channel(c: float) -> float:
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in color[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(fg: RGBA, bg: RGBA) -> float:
    assert fg[3] == 1.0 and bg[3] == 1.0, "composite translucent colors first"
    lighter, darker = sorted((relative_luminance(fg), relative_luminance(bg)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def resolve(theme: dict[str, str], spec) -> RGBA:
    """A token name, a literal color, or ("over", top, bottom) composited bottom-up."""
    if isinstance(spec, tuple):
        _, top, bottom = spec
        return composite(resolve(theme, top), resolve(theme, bottom))
    return parse_color(theme[spec] if spec.startswith("--") else spec)


def test_helpers():
    assert parse_color("#ffffff") == (255, 255, 255, 1.0)
    assert parse_color("rgb(27 26 24 / 0.75)") == (27, 26, 24, 0.75)
    assert round(contrast(parse_color("#000000"), parse_color("#ffffff")), 2) == 21.0
    # rgb(255 255 255 / .6) over #f4f2ee → ≈ #fbfaf8 (research.md §14, light unavailable card)
    assert [round(c) for c in composite((255, 255, 255, 0.6), parse_color("#f4f2ee"))[:3]] == [251, 250, 248]


# --- Token blocks -----------------------------------------------------------------------

REQUIRED_TOKENS = {
    "--color-bg",
    "--color-surface",
    "--color-text",
    "--color-muted",
    "--color-faint",
    "--color-border",
    "--color-media",
    "--color-accent",
    "--color-accent-ink",
    "--color-link",
    "--color-header",
    "--color-unavailable",
    "--color-tag-muted",
    "--color-tag-muted-ink",
    "--color-control",
    "--color-card-border",
    "--shadow",
}


def test_dark_blocks_are_identical():
    assert DARK_AUTO == DARK_CHOSEN


def test_color_scheme_per_theme():
    assert LIGHT["color-scheme"] == "light"
    assert DARK_CHOSEN["color-scheme"] == "dark"


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_every_theme_defines_every_color_token(theme):
    assert REQUIRED_TOKENS <= THEMES[theme].keys()


def test_light_faint_is_darkened():
    assert LIGHT["--color-faint"] == "#75716a"


def test_dark_cards_get_a_border():
    assert LIGHT["--color-card-border"] == "transparent"
    assert DARK_CHOSEN["--color-card-border"] == DARK_CHOSEN["--color-border"]


def test_no_hard_coded_colors_outside_token_blocks():
    """Every color in rules lives in a token, so both themes cover the whole page."""
    rules = CSS
    for block in (
        _block(r"^(:root\s*\{.*?\})"),
        _block(r"(@media\s*\(prefers-color-scheme:\s*dark\).*?\}\s*\})"),
        _block(r'(:root\[data-theme="dark"\]\s*\{.*?\})'),
    ):
        rules = rules.replace(block, "")
    rules = re.sub(r"/\*.*?\*/", "", rules, flags=re.S)
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", rules)


def test_hidden_attribute_wins():
    assert re.search(r"\[hidden\]\s*\{\s*display:\s*none\s*!important;?\s*\}", CSS)


def test_images_are_never_filtered_by_theme():
    for block in (DARK_AUTO, DARK_CHOSEN):
        assert not any("filter" in name for name in block)
    dark_sections = _block(r"(@media\s*\(prefers-color-scheme:\s*dark\).*?\}\s*\})") + _block(
        r'(:root\[data-theme="dark"\][^{]*\{.*?\})'
    )
    assert "filter" not in dark_sections


# --- Contrast pairs (research.md §14) -------------------------------------------------------

TEXT = 4.5
UI = 3.0
WHITE = "#ffffff"  # a white product photo behind a translucent tag

UNAVAILABLE_CARD = ("over", "--color-unavailable", "--color-bg")
HEADER = ("over", "--color-header", "--color-bg")

PAIRS = [
    # theme, what, foreground, background, minimum
    ("light", "text on surface", "--color-text", "--color-surface", TEXT),
    ("light", "text on bg", "--color-text", "--color-bg", TEXT),
    ("light", "muted on surface", "--color-muted", "--color-surface", TEXT),
    ("light", "muted on bg", "--color-muted", "--color-bg", TEXT),
    ("light", "faint on surface", "--color-faint", "--color-surface", TEXT),
    ("light", "faint on unavailable card", "--color-faint", UNAVAILABLE_CARD, TEXT),
    ("light", "discount tag", "--color-accent-ink", "--color-accent", TEXT),
    (
        "light",
        "unavailable tag over media",
        "--color-tag-muted-ink",
        ("over", "--color-tag-muted", "--color-media"),
        TEXT,
    ),
    ("light", "unavailable tag over white photo", "--color-tag-muted-ink", ("over", "--color-tag-muted", WHITE), TEXT),
    ("light", "toggle border on header", "--color-control", HEADER, UI),
    ("light", "toggle icon on header", "--color-text", HEADER, UI),
    ("dark", "text on surface", "--color-text", "--color-surface", TEXT),
    ("dark", "text on bg", "--color-text", "--color-bg", TEXT),
    ("dark", "muted on surface", "--color-muted", "--color-surface", TEXT),
    ("dark", "muted on bg", "--color-muted", "--color-bg", TEXT),
    ("dark", "faint on surface", "--color-faint", "--color-surface", TEXT),
    ("dark", "faint on unavailable card", "--color-faint", UNAVAILABLE_CARD, TEXT),
    ("dark", "discount tag", "--color-accent-ink", "--color-accent", TEXT),
    (
        "dark",
        "unavailable tag over media",
        "--color-tag-muted-ink",
        ("over", "--color-tag-muted", "--color-media"),
        TEXT,
    ),
    ("dark", "unavailable tag over white photo", "--color-tag-muted-ink", ("over", "--color-tag-muted", WHITE), TEXT),
    ("dark", "toggle border on bg", "--color-control", "--color-bg", UI),
    ("dark", "toggle border on surface", "--color-control", "--color-surface", UI),
    ("dark", "text on header", "--color-text", HEADER, TEXT),
    # Grouped view (specs/005 in dark mode): back link, "Ver todo" button, brand label.
    ("light", "back link on header", "--color-link", HEADER, TEXT),
    ("dark", "back link on header", "--color-link", HEADER, TEXT),
    ("light", "link color on surface", "--color-link", "--color-surface", TEXT),
    ("dark", "link color on surface", "--color-link", "--color-surface", TEXT),
    ("light", "view-all button", "--color-bg", "--color-text", TEXT),
    ("dark", "view-all button", "--color-bg", "--color-text", TEXT),
]


@pytest.mark.parametrize(("theme", "what", "fg", "bg", "minimum"), PAIRS, ids=[f"{p[0]}: {p[1]}" for p in PAIRS])
def test_contrast(theme, what, fg, bg, minimum):
    tokens = THEMES[theme]
    ratio = contrast(resolve(tokens, fg), resolve(tokens, bg))
    assert ratio >= minimum, f"{theme} {what}: {ratio:.2f} < {minimum}"


def test_both_themes_are_covered_by_the_pair_table():
    assert {pair[0] for pair in PAIRS} == {"light", "dark"}
