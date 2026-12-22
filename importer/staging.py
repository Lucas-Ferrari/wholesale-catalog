"""
The staged-row structure every parser produces (constitution VI).

A price list row has amounts; a photo catalog row has only a code and photos.
"""

from dataclasses import asdict, dataclass, field
from decimal import Decimal

PRICE_LIST = "price_list"
PHOTO_CATALOG = "photo_catalog"


@dataclass
class StagedRow:
    kind: str
    source: str  # file name
    page: int
    code: str  # as written in the file
    color: str = ""
    line: str = ""  # section title of the table
    size_curve: str = ""
    sold_out: bool = False
    list_price: Decimal | None = None
    discount_pct: Decimal | None = None
    final_amount: Decimal | None = None
    photos: list[str] = field(default_factory=list)  # keys into the parse result, then storage paths
    problems: list[str] = field(default_factory=list)

    def to_json(self) -> dict:
        data = asdict(self)
        for name in _AMOUNTS:
            data[name] = None if data[name] is None else str(data[name])
        return data

    @classmethod
    def from_json(cls, data: dict) -> StagedRow:
        amounts = {name: None if data[name] is None else Decimal(data[name]) for name in _AMOUNTS}
        return cls(**{**data, **amounts})


_AMOUNTS = ("list_price", "discount_pct", "final_amount")


@dataclass
class ParseResult:
    kind: str
    rows: list[StagedRow] = field(default_factory=list)
    photos: dict[str, bytes] = field(default_factory=dict)  # content hash -> JPEG
    warnings: list[str] = field(default_factory=list)
