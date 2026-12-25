"""From a PDF to checked figures."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from mizania.check.decide import Verdict, grain_of, judge
from mizania.documents.locate import Found, statements
from mizania.documents.pages import Document, Page
from mizania.documents.table import Table, read_table
from mizania.extract.facts import Fact, read_facts


@dataclass
class Reading:
    found: dict[str, Found]
    tables: dict[str, Table]
    units: dict[str, float]
    facts: list[Fact]
    pages: dict[int, Page]
    notes: list[str] = field(default_factory=list)

    @property
    def grain(self) -> float:
        return grain_of(self.facts, self.units)

    def judged(self) -> dict[tuple[str, int], Verdict]:
        return judge(self.facts, self.tables, self.units, any(t.unit for t in self.tables.values()))


def read(document: Document, expected_year: int | None = None, french: bool = False) -> Reading:
    """Find the statements, read them, and keep only figures whose place is known."""
    found = statements(document)
    pages = {n: document.page(n) for f in found.values() for n in f.pages}
    tables = {s: read_table([pages[n] for n in f.pages], expected_year, french) for s, f in found.items()}
    tables = {s: t for s, t in tables.items() if t.years and t.rows}
    notes = [f"{s}: statement not found" for s in ("balance", "income", "cash_flow") if s not in tables]
    known = [t.unit for t in tables.values() if t.unit]
    usual = Counter(known).most_common(1)[0][0] if known else 1.0
    if not known:
        notes.append("the unit is not written on any statement")
    units = {}
    for s, t in tables.items():
        if t.unit is None:
            notes.append(f"{s}: unit taken from the other statements")
        units[s] = t.unit or usual
    facts = [fact for s, t in tables.items() for fact in read_facts(s, t, units[s])]
    return Reading(found, tables, units, facts, pages, notes)
