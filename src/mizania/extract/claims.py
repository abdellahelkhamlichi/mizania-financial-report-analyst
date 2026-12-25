"""A language model may point at a figure; it is never believed.

What it says is a claim: "in this statement, the row called X shows Y for the year Z". The claim is looked up in the table that code
read from the page. If no cell of that row and that year shows that figure, the claim is thrown away. If the cell exists, the figure
stored is the one of the page, and it goes through the same checks as any other.
"""

from __future__ import annotations

from dataclasses import dataclass

from mizania.config import ROOT, fields
from mizania.documents.numbers import parse
from mizania.documents.pages import squash
from mizania.documents.table import Table
from mizania.extract.facts import Fact, _matches, box_of
from mizania.llm.client import Model, read_json

SCHEMA = {
    "type": "array",
    "items": {"type": "object", "required": ["field", "year", "label", "printed"], "properties": {
        "field": {"type": "string"}, "year": {"type": "integer"}, "label": {"type": "string"}, "printed": {"type": "string"}}}}


@dataclass(frozen=True)
class Refused:
    claim: dict
    reason: str


def ask(model: Model, statement: str, text: str, years: list[int]) -> list[dict]:
    """Show the statement to the model and return its claims, whatever they are worth."""
    wanted = "\n".join(f"- {n}: {f.names['en']}" for n, f in fields().items() if f.statement == statement)
    user = f"Fields:\n{wanted}\n\nYears: {', '.join(map(str, years))}\n\n<statement>\n{text}\n</statement>"
    answer = read_json(model.complete((ROOT / "prompts" / "extract.md").read_text(), user, SCHEMA))
    return [c for c in answer if isinstance(c, dict)] if isinstance(answer, list) else []


def ground(statement: str, claims: list[dict], table: Table, unit: float, french: bool = False) -> tuple[list[Fact], list[Refused]]:
    """Keep the claims that the page supports."""
    facts, refused, seen = [], [], set()
    for claim in claims:
        reason, fact = _look_up(statement, claim, table, unit, french)
        if fact and (fact.field, fact.year) in seen:
            reason, fact = "a second claim for the same figure", None
        if fact:
            seen.add((fact.field, fact.year))
            facts.append(fact)
        else:
            refused.append(Refused(claim, reason))
    return facts, refused


def _look_up(statement: str, claim: dict, table: Table, unit: float, french: bool) -> tuple[str, Fact | None]:
    name, year = claim.get("field"), claim.get("year")
    spec = fields().get(name) if isinstance(name, str) else None
    if spec is None or spec.statement != statement:
        return "no such field in this statement", None
    value = parse(str(claim.get("printed", "")), french)
    if value is None:
        return "not a figure", None
    if year not in table.years:
        return "no such year in this statement", None
    label = squash(str(claim.get("label", "")))
    rows = [r for r in table.rows if label and label in (r.key, squash(r.above + r.label))]
    if not rows:
        return "no such row in this statement", None
    for row in rows:
        cell = row.cells.get(year)
        if cell is not None and cell.value == value:
            if not any(_matches(spec, p, row) for p in spec.patterns):
                return "the row is not known to mean this field", None
            amount = abs(value * unit) if spec.outflow and name != "income_tax" else value * unit
            return "", Fact(name, year, amount, cell.text, row.page, row.label, box_of(cell), "model")
    return "the row does not show this figure for this year", None
