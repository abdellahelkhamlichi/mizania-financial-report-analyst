"""A figure is never stored alone: it keeps its page, its row and the exact words it was read from."""

from __future__ import annotations

import re
from dataclasses import dataclass

from mizania.config import fields
from mizania.documents.pages import squash
from mizania.documents.table import Cell, Row, Table

NOTE = re.compile(r"(?:\s+[-–]?\s*\d{1,2}(?:\.\d{1,2})*\.?)+\s*$")


@dataclass(frozen=True)
class Fact:
    field: str
    year: int
    value: float                    # in units of currency
    printed: str                    # exactly as printed
    page: int
    label: str
    box: tuple[float, float, float, float]          # where the figure stands on the page
    reader: str = "rules"


def read_facts(statement: str, table: Table, unit: float) -> list[Fact]:
    """Match rows with the fields of the statement. No row matches two fields unless one is a fallback of the other."""
    facts = []
    for name, spec in fields().items():
        if spec.statement != statement:
            continue
        row = _find(spec, table.rows)
        if row is None:
            continue
        for year, cell in row.cells.items():
            value = cell.value * unit
            if spec.outflow and name != "income_tax":
                value = abs(value)
            facts.append(Fact(name, year, value, cell.text, row.page, row.label, box_of(cell)))
    return facts


def box_of(cell: Cell) -> tuple[float, float, float, float]:
    return cell.words[0].x0, min(w.y0 for w in cell.words), cell.words[-1].x1, max(w.y1 for w in cell.words)


def _find(spec, rows: list[Row]) -> Row | None:
    for pattern in spec.patterns:
        hits = [r for r in rows if _matches(spec, pattern, r)]
        if hits:
            return hits[-1] if spec.pick == "last" else hits[0]
    return None


def _matches(spec, pattern, row: Row) -> bool:
    options = [row.key]
    bare = NOTE.sub("", row.label)                                   # 'Stocks 9': the 9 is a note number
    if bare != row.label:
        options.append(squash(bare))
    if row.above:
        options.append(squash(row.above + row.label))
    return any(o and pattern.match(o) and not (spec.reject and spec.reject.search(o)) for o in options)
