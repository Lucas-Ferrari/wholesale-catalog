"""
Deterministic checks of the public link page against a RUNNING server (stdlib only).

    python3 .claude/skills/verify-ui/check_public_page.py URL [--single URL] [--gone URL]

URL is the "Cliente Demo" link printed by `manage.py seed_demo` (several groups). --single is the
"Cliente Demo Una Línea" link. --gone is a deactivated link (optional).
Prints one PASS/FAIL line per check and exits 1 if anything failed.
"""

import argparse
import html as html_lib
import re
import sys
import urllib.error
import urllib.request
from urllib.parse import urljoin, urlsplit

PRICE = re.compile(r"\$ \d{1,3}(\.\d{3})*,\d{2}")
# Demo product "Runner Pro" (seed_demo): 48237.50 with 15% off = 41001.875, rounded half up.
KNOWN_PRICES = ("$ 48.237,50", "$ 41.001,88")
PRIVATE_HEADERS = {
    "Cache-Control": "no-store",
    "X-Robots-Tag": "noindex",
    "Referrer-Policy": "no-referrer",
}

failures: list[str] = []


def check(ok: bool, name: str, fix: str) -> None:
    print(f"PASS  {name}" if ok else f"FAIL  {name}\n      fix: {fix}")
    if not ok:
        failures.append(name)


def fetch(url: str, method: str = "GET"):
    if not url.startswith(("http://", "https://")):
        raise SystemExit(f"Refusing non-HTTP URL: {url}")
    request = urllib.request.Request(url, method=method)  # noqa: S310  (scheme checked above)
    try:
        with urllib.request.urlopen(request, timeout=10) as r:  # noqa: S310  (scheme checked above)
            return r.status, r.headers, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read().decode("utf-8", "replace")


def check_headers(label: str, headers) -> None:
    for header, expected in PRIVATE_HEADERS.items():
        actual = headers.get(header, "")
        check(
            expected in actual,
            f"{label}: {header} contains {expected} (got {actual!r})",
            "Set the header in links/views.py for every link page state; don't edit this check.",
        )


def check_javascript_is_optional(label: str, html: str) -> None:
    """Only the two theme scripts (specs/002): everything else must be in the server HTML."""
    scripts = re.findall(r"<script\b[^>]*>(.*?)</script>", html, re.I | re.S)
    theme = len(scripts) == 2 and "catalog-theme" in scripts[0] and "public/theme" in html
    check(
        theme and not re.search(r"\son[a-z]+\s*=|javascript:", html, re.I),
        f"{label}: no JavaScript besides the theme scripts",
        "Render it server-side in the template (constitution III); remove the script.",
    )
    check(
        not re.search(r"\bfinal", re.sub(r"<script\b.*?</script>|<[^>]+>", " ", html, flags=re.S), re.I),
        f'{label}: visible text never says "final"',
        "The base price is the list price (specs/007); reword the string.",
    )


def check_prices(label: str, html: str) -> list[str]:
    prices = [p.strip() for p in re.findall(r'class="price__(?:final|base)">([^<]*)<', html)]
    bad = [p for p in prices if not PRICE.fullmatch(p)]
    check(
        bool(prices) and not bad,
        f"{label}: {len(prices)} prices in server HTML, all es-AR (bad: {bad[:3]})",
        "Format prices with the `ars` filter (catalog/templatetags/money.py).",
    )
    return prices


def fetch_page(label: str, url: str) -> str:
    status, headers, html = fetch(url)
    check(status == 200, f"{label}: status 200 (got {status})", "Run seed_demo --reset, check the server log.")
    check_headers(label, headers)
    check_javascript_is_optional(label, html)
    return html


def check_groups(url: str, index: str) -> None:
    """The card screen, "Ver todo" and one group (specs/005-grouped-client-view)."""
    groups = re.findall(r'<a class="group-card[^"]*" href="([^"]+)"', index)
    check(len(groups) >= 2, f"card screen: {len(groups)} group cards", "See links/views.py (_groups).")
    check("price__" not in index, "card screen: no product prices", "Cards show title, count and cover only.")
    check("Andes Calzados" in index, "card screen: shows the factory name", "The factory is the brand (specs/007).")
    check("5555-0000" not in index, "card screen: no factory contact", "Only the factory's name is public.")
    check("?ver=todo" in index, 'card screen: offers "Ver todo"', "Restore it in link_detail.html.")

    everything = fetch_page("ver todo", f"{url}?ver=todo")
    headings = everything.count('class="group__title"')
    check(headings == len(groups), f"ver todo: one heading per group ({headings})", "See link_detail.html.")
    prices = check_prices("ver todo", everything)
    check('class="card__brand"' in everything, "ver todo: product cards show the factory name", "See _product_card.")
    check(
        "5555-0000" not in everything and "Fábrica de demostración" not in everything,
        "ver todo: no factory contact or notes",
        "Only the factory's name is public.",
    )
    unavailable = re.findall(r'<article class="card card--unavailable">.*?</article>', everything, re.S)
    check(
        bool(unavailable) and not any("price__" in card for card in unavailable),
        f"ver todo: {len(unavailable)} unavailable card(s) with no price",
        "See links/templates/links/_product_card.html.",
    )
    check(" popover " in everything, "ver todo: product detail popover present", "See _product_card.html.")
    for expected in KNOWN_PRICES:
        check(
            expected in prices,
            f"ver todo: shows {expected}",
            "If demo data was edited, run seed_demo --reset; otherwise fix catalog/pricing.py.",
        )

    if groups:
        group = fetch_page("one group", urljoin(url, html_lib.unescape(groups[0])))
        shown = len(check_prices("one group", group))
        check(0 < shown < len(prices), "one group: only that group's products", "See links/views.py.")
        check('class="back-link"' in group, "one group: has a way back", "Restore header_nav.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--single", help="a link whose products form one group")
    parser.add_argument("--gone", help="a deactivated or expired link URL")
    args = parser.parse_args()
    parts = urlsplit(args.url)
    base = f"{parts.scheme}://{parts.netloc}"

    status, headers, html = fetch(args.url)
    check(status == 200, f"active link: status 200 (got {status})", "Run seed_demo --reset, check the server log.")
    check_headers("active link", headers)
    check_javascript_is_optional("active link", html)
    check('name="viewport"' in html, "active link: has a viewport meta", "Restore it in base_public.html.")
    check('name="robots" content="noindex' in html, "active link: noindex meta", "Restore it in base_public.html.")
    check("/admin" not in html, "active link: no admin URL", "Remove the admin link (constitution III).")

    check_groups(args.url, html)

    if args.single:
        single = fetch_page("single group", args.single)
        check('class="group-card' not in single, "single group: no card screen", "See links/views.py.")
        check_prices("single group", single)

    css = re.search(r'<link rel="stylesheet" href="([^"]+)"', html)
    css_status = fetch(urljoin(base, css.group(1)))[0] if css else None
    check(css_status == 200, f"stylesheet loads (got {css_status})", "Start the server with DEBUG=true (.env).")

    status, headers, _ = fetch(args.url, method="HEAD")
    check(status == 200, f"HEAD: status 200 (got {status})", "Public views use require_safe.")
    status = fetch(args.url, method="POST")[0]
    check(status in (403, 405), f"POST: refused (got {status})", "Public views are GET/HEAD only.")

    status, headers, html = fetch(f"{base}/c/zzzzzzzz/")
    check(status == 404, f"unknown code: status 404 (got {status}; 429 = wait 10 min)", "See links/views.py.")
    check_headers("unknown code", headers)

    if args.gone:
        status, headers, html = fetch(args.gone)
        check(status == 410, f"deactivated link: status 410 (got {status})", "See ClientLink.state.")
        check_headers("deactivated link", headers)
        check("price__" not in html, "deactivated link: shows no prices", "Never render products when not active.")

    print(f"\n{len(failures)} failed" if failures else "\nall checks passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
