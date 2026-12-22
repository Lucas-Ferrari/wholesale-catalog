"""What a browser would submit from a rendered HTML form (test helper, no dependency).

`form_data(html, form_id)` returns `{name: [values]}` for the successful controls of the form:
hidden/text inputs, checked radios and checkboxes, selected options (or a single select's first
option when none is selected), and textareas. Submit buttons and file inputs are left out.
"""

from html.parser import HTMLParser


class _FormParser(HTMLParser):
    def __init__(self, form_id: str | None, form_attr: tuple[str, str] | None):
        super().__init__(convert_charrefs=True)
        self.form_id = form_id
        self.form_attr = form_attr
        self.depth = 0  # > 0 while inside the wanted form
        self.found = False
        self.attrs: dict[str, str | None] = {}
        self.pairs: list[tuple[str, str]] = []
        self._select: dict | None = None
        self._textarea: dict | None = None

    def _is_wanted(self, attrs: dict) -> bool:
        if self.form_id is not None:
            return attrs.get("id") == self.form_id
        if self.form_attr is not None:
            return attrs.get(self.form_attr[0]) == self.form_attr[1]
        return True

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form":
            if self.depth:
                self.depth += 1
            elif not self.found and self._is_wanted(attrs):
                self.depth, self.found, self.attrs = 1, True, attrs
            return
        if not self.depth:
            return
        name = attrs.get("name")
        if tag == "input" and name and "disabled" not in attrs:
            kind = (attrs.get("type") or "text").lower()
            if kind in {"submit", "button", "image", "reset", "file"}:
                return
            if kind in {"radio", "checkbox"}:
                if "checked" in attrs:
                    self.pairs.append((name, attrs.get("value") or "on"))
                return
            self.pairs.append((name, attrs.get("value") or ""))
        elif tag == "select" and name and "disabled" not in attrs:
            self._select = {"name": name, "multiple": "multiple" in attrs, "options": [], "selected": []}
        elif tag == "option" and self._select is not None:
            value = attrs.get("value")
            self._select["options"].append(value)
            if "selected" in attrs:
                self._select["selected"].append(value)
            if value is None:
                self._select["pending_text"] = len(self._select["options"]) - 1
        elif tag == "textarea" and name and "disabled" not in attrs:
            self._textarea = {"name": name, "text": ""}

    def handle_data(self, data):
        if self._textarea is not None:
            self._textarea["text"] += data

    def handle_endtag(self, tag):
        if tag == "form" and self.depth:
            self.depth -= 1
        elif tag == "select" and self._select is not None:
            select = self._select
            values = select["selected"] or ([] if select["multiple"] else select["options"][:1])
            self.pairs.extend((select["name"], value or "") for value in values)
            self._select = None
        elif tag == "textarea" and self._textarea is not None:
            text = self._textarea["text"]
            self.pairs.append((self._textarea["name"], text[1:] if text.startswith("\n") else text))
            self._textarea = None


class Form:
    def __init__(self, parser: _FormParser):
        self.attrs = parser.attrs
        self.pairs = parser.pairs

    @property
    def data(self) -> dict[str, list[str]]:
        result: dict[str, list[str]] = {}
        for name, value in self.pairs:
            result.setdefault(name, []).append(value)
        return result

    @property
    def field_count(self) -> int:
        return len(self.pairs)


def parse_form(html: str, form_id: str | None = None, *, attr: tuple[str, str] | None = None) -> Form:
    parser = _FormParser(form_id, attr)
    parser.feed(html)
    assert parser.found, f"form {form_id or attr} not found in the page"
    return Form(parser)


def form_data(html: str, form_id: str | None = None, *, attr: tuple[str, str] | None = None) -> dict[str, list[str]]:
    return parse_form(html, form_id, attr=attr).data
