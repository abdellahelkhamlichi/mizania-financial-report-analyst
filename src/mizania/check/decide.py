"""Accept a figure, or send it to a person. The reasons are always given."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from mizania.check.rules import ORDER, RULES, close, holds
from mizania.check.sums import add_up
from mizania.config import fields, settings
from mizania.documents.table import Table
from mizania.extract.facts import Fact


@dataclass
class Verdict:
    fact: Fact
    witnesses: list[str] = field(default_factory=list)
    doubts: list[str] = field(default_factory=list)
    restated: float | None = None   # value given by a later report, when it changed the past

    @property
    def accepted(self) -> bool:
        return bool(self.witnesses) and not self.doubts


def judge(facts: list[Fact], tables: dict[str, Table], units: dict[str, float], unit_is_known: bool = True) -> dict[tuple[str, int], Verdict]:
    """Checks that need one report only."""
    verdicts = {(f.field, f.year): Verdict(f) for f in facts}
    unit = max(units.values(), default=1.0)
    sums = {(s, y): add_up(t, y) for s, t in tables.items() for y in t.years}
    rows = {(s, r.page, r.label): i for s, t in tables.items() for i, r in enumerate(t.rows)}
    for (_, year), v in verdicts.items():
        for statement in tables:
            index = rows.get((statement, v.fact.page, v.fact.label))
            total = sums.get((statement, year), {}).get(index)
            if total is not None and _is_cell(tables[statement].rows[index], year, v.fact, units[statement]):
                v.witnesses.append(f"adds up to: {total}")
                break
    by_year: dict[int, dict[str, float]] = defaultdict(dict)
    for (name, year), v in verdicts.items():
        by_year[year][name] = v.fact.value
    for year, values in by_year.items():
        for rule in RULES:
            result = holds(rule, values, unit)
            for name in rule.fields if result is not None else ():
                if result:
                    verdicts[name, year].witnesses.append(rule.says)
                elif rule.hard:
                    verdicts[name, year].doubts.append(f"fails: {rule.says}")
        group, total = verdicts.get(("net_income", year)), verdicts.get(("net_income_total", year))
        if group and total and values.get("noncontrolling") and group.fact.box == total.fact.box:
            group.doubts.append("there are minority interests, but the shareholders' part of net income was not found")
        for small, large in ORDER:
            if small in values and large in values and abs(values[small]) > abs(values[large]) * 1.001:
                for name in (small, large):
                    verdicts[name, year].doubts.append(f"{small} is larger than {large}")
    years = sorted(by_year)
    limit = settings()["checks"]["jump"]
    for before, after in zip(years, years[1:], strict=False):
        for name in by_year[before].keys() & by_year[after].keys():
            a, b = abs(by_year[before][name]), abs(by_year[after][name])
            if min(a, b) > 20 * unit and max(a, b) / min(a, b) > limit and "adds up" not in " ".join(verdicts[name, after].witnesses):
                verdicts[name, after].doubts.append(f"moved more than {limit} times in one year")
    if not unit_is_known:
        for v in verdicts.values():
            v.doubts.append("the unit is not written on any statement")
    for pair in (("net_income_total", "net_income_cash_flow"), ("cash", "cash_end")):                # thousands on one page, millions on another
        for year, values in by_year.items():
            if all(n in values for n in pair) and _scale_apart(values[pair[0]], values[pair[1]]):
                for (_, y), v in verdicts.items():
                    if y == year:
                        v.doubts.append("two statements do not use the same unit")
    return verdicts


def _scale_apart(a: float, b: float) -> bool:
    """One amount is about 1,000 or 1,000,000 times the other."""
    a, b = sorted((abs(a), abs(b)))
    return a > 0 and any(abs(b / a / k - 1) < 0.02 for k in (1e3, 1e6))


def _is_cell(row, year: int, fact: Fact, unit: float) -> bool:
    cell = row.cells.get(year)
    return cell is not None and close(abs(cell.value * unit), abs(fact.value), unit)


def compare(older: dict, newer: dict, unit: float) -> None:
    """The next report prints the same year again. Equal: one more witness. Different: a restatement, or a mistake.

    A few differences among many equal figures are restatements, and both reports are right. When most figures of a statement
    differ, the columns or the unit may be wrong: everything in it goes to a person.
    """
    shared = [k for k in older if k in newer]
    same = {k: close(older[k].fact.value, newer[k].fact.value, unit) for k in shared}
    counts = Counter((fields()[k[0]].statement, k[1], same[k]) for k in shared)
    for key in shared:
        a, b = older[key], newer[key]
        statement = fields()[key[0]].statement
        if same[key]:
            a.witnesses.append("same figure in the next report")
            b.witnesses.append("same figure in the previous report")
        else:
            a.restated = b.fact.value
            for side in (a, b):
                if not any(w.startswith("adds up") for w in side.witnesses):
                    side.doubts.append("another report gives a different figure")
                elif _scale_apart(a.fact.value, b.fact.value):
                    side.doubts.append("another report gives this figure in another unit")
        if counts[statement, key[1], False] > counts[statement, key[1], True]:
            for side in (a, b):
                side.doubts.append("most figures of this statement differ in another report")
