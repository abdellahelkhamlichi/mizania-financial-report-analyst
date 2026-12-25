"""A figure is never stored alone: it keeps its page, its row and the exact words it was read from."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from functools import lru_cache

from mizania.config import fields
from mizania.documents.pages import squash
from mizania.documents.table import Cell, Row, Table

NOTE = re.compile(r"(?:\s*\((?:[a-z]|\d{1,2})\))+\s*$|(?:\s+[-–]?\s*\d{1,2}(?:\.\d{1,2})*\.?)+\s*$")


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
            if spec.outflow and name != "income_tax":                # the tax can be a gain: its sign is settled below
                value = abs(value)
            facts.append(Fact(name, year, value, cell.text, row.page, row.label, box_of(cell)))
    return _sign_of_tax(facts, statement, table) if statement == "income" else facts


def _sign_of_tax(facts: list[Fact], statement: str, table: Table) -> list[Fact]:
    """The tax is stored as a cost: positive when paid, negative when received, whatever the parentheses mean in this report."""
    by = {(f.field, f.year): f for f in facts}
    turn = 0
    for year in table.years:
        before, tax, after = (by.get((n, year)) for n in ("pretax_income", "income_tax", "net_income_total"))
        if before and tax and after and tax.value:
            turn += 1 if abs(before.value + tax.value - after.value) < abs(before.value - tax.value - after.value) else -1
    if turn == 0:
        costs = [c.value for r in table.rows for c in r.cells.values() if re.match(r"costs?of|interestexpense|totalcost", r.key)]
        turn = 1 if costs and sum(v < 0 for v in costs) > len(costs) / 2 else -1
    return [replace(f, value=-f.value) if f.field == "income_tax" and turn > 0 else f for f in facts]


def box_of(cell: Cell) -> tuple[float, float, float, float]:
    return cell.words[0].x0, min(w.y0 for w in cell.words), cell.words[-1].x1, max(w.y1 for w in cell.words)


def _find(spec, rows: list[Row]) -> Row | None:
    for pattern in spec.patterns:
        hits = _hits(spec, pattern, rows)
        if hits:
            return rows[hits[-1] if spec.pick == "last" else hits[0]]
    return None


def _hits(spec, pattern, rows: list[Row]) -> list[int]:
    hits = [k for k, r in enumerate(rows) if matches(spec, pattern, r)]
    for wanted in (
        lambda k: not (k + 1 < len(rows) and re.match(r"less.*(allowance|accumulated)", rows[k + 1].key)),   # gross amount: the net one follows
        lambda k: not spec.after or any(spec.after.match(r.key) for r in rows[:k]),
        lambda k: not spec.before or any(spec.before.match(r.key) for r in rows[k:]),
    ):
        hits = [k for k in hits if wanted(k)] or hits
    return hits


def rivals(name: str, rows: list[Row], year: int) -> int:
    """Other rows with the same kind of name and another figure: preferred and common dividends, for example."""
    spec = fields()[name]
    if spec.pick == "last":
        return 0
    for pattern in spec.patterns:
        values = {abs(rows[k].cells[year].value) for k in _hits(spec, pattern, rows) if year in rows[k].cells}
        if values:
            return sum(v > 0.002 * max(values) for v in values) - 1              # amounts per share are not rivals
    return 0


@lru_cache(maxsize=100_000)
def _speaks_for_itself(name: str, key: str) -> bool:
    """'Income tax expense' is a full name: the unfinished line above it belongs to something else."""
    spec = fields()[name]
    return any(p.match(key) for f in fields().values() if f.statement == spec.statement and f.name != name for p in f.patterns)


def matches(spec, pattern, row: Row) -> bool:
    return _matches(spec.name, pattern, row.label, row.above)


@lru_cache(maxsize=400_000)
def _matches(name: str, pattern: re.Pattern, label: str, above: str) -> bool:
    spec, key = fields()[name], squash(label)
    options = [key]
    bare = NOTE.sub("", label)                                       # 'Stocks 9': the 9 is a note number
    if bare != label:
        options.append(squash(bare))
    if above and not _speaks_for_itself(name, key):
        heading = squash(above)
        if not pattern.match(heading):                               # a complete name above is a heading, not the start of this label
            options.append(squash(above + label))
    return any(o and pattern.match(o) and not (spec.reject and spec.reject.search(o)) for o in options)
