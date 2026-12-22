"""
Money is exact and priced in one place (constitution II). Static AST checks over catalog/, links/ and importer/.
"""

import ast
import re
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCANNED = ("catalog", "links", "importer")
PRICING = "catalog/pricing.py"
PRICE_NAME = re.compile(r"price|discount|precio|descuento", re.IGNORECASE)

USE_DECIMAL = "Use decimal.Decimal (from a str or int) and models/forms.DecimalField."
USE_PRICING = "Call catalog.pricing.final_price(base_price, discount_pct); price math lives only there."


def _sources() -> Iterator[tuple[str, ast.Module]]:
    for package in SCANNED:
        for path in sorted((ROOT / package).rglob("*.py")):
            name = path.relative_to(ROOT).as_posix()
            yield name, ast.parse(path.read_text(encoding="utf-8"), filename=name)


def _identifiers(node: ast.AST) -> Iterator[str]:
    """Names, attributes and strings (F("base_price"), row["price"]) used inside an expression."""
    for child in ast.walk(node):
        if isinstance(child, ast.Name):
            yield child.id
        elif isinstance(child, ast.Attribute):
            yield child.attr
        elif isinstance(child, ast.Constant) and isinstance(child.value, str):
            if child.value.isidentifier():
                yield child.value


def _float_violations(tree: ast.Module) -> Iterator[tuple[int, str]]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "float":
            yield node.lineno, "float() call"
        elif (
            (isinstance(node, ast.Name) and node.id == "FloatField")
            or (isinstance(node, ast.Attribute) and node.attr == "FloatField")
            or (isinstance(node, ast.alias) and node.name == "FloatField")
        ):
            yield node.lineno, "FloatField"
        elif isinstance(node, ast.BinOp | ast.AugAssign | ast.Compare):
            if isinstance(node, ast.BinOp):
                operands = [node.left, node.right]
            elif isinstance(node, ast.AugAssign):
                operands = [node.value]
            else:
                operands = [node.left, *node.comparators]
            # Only next to prices: e.g. drawing coordinates may use float literals.
            has_float = any(isinstance(o, ast.Constant) and isinstance(o.value, float) for o in operands)
            if has_float and any(PRICE_NAME.search(name) for name in _identifiers(node)):
                yield node.lineno, "float literal in price arithmetic or comparison"


def _pricing_violations(tree: ast.Module) -> Iterator[tuple[int, str]]:
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "final_price":
            # Read-only properties may expose an already computed value under the same name.
            if not node.decorator_list:
                yield node.lineno, "second definition of final_price"
        elif isinstance(node, ast.BinOp | ast.AugAssign):
            # `a | b` on these is a type union or Q() combination, not money math.
            if isinstance(node.op, ast.BitOr | ast.BitAnd):
                continue
            if any(PRICE_NAME.search(name) for name in _identifiers(node)):
                yield node.lineno, "price arithmetic"


def test_no_floats():
    found = [f"{name}:{line}: {what}" for name, tree in _sources() for line, what in _float_violations(tree)]
    assert not found, f"Floating point is banned for money. {USE_DECIMAL}\n" + "\n".join(found)


def test_prices_are_computed_only_in_pricing_module():
    found = [
        f"{name}:{line}: {what}"
        for name, tree in _sources()
        if name != PRICING
        for line, what in _pricing_violations(tree)
    ]
    assert not found, f"Price computation outside {PRICING}. {USE_PRICING}\n" + "\n".join(found)


def test_final_price_is_defined_in_pricing_module():
    tree = dict(_sources())[PRICING]
    assert any(isinstance(n, ast.FunctionDef) and n.name == "final_price" for n in tree.body), (
        f"{PRICING} must define final_price; it is the only price function (constitution II)."
    )
