"""Accept a figure, or send it to a person. The reasons are always given."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

from mizania.check.rules import ORDER, RULES, close, holds
from mizania.check.sums import add_up
from mizania.config import fields, settings
from mizania.documents.table import Table
from mizania.extract.facts import Fact, rivals


@dataclass
class Verdict:
    fact: Fact
    witnesses: list[str] = field(default_factory=list)
    doubts: list[str] = field(default_factory=list)
    restated: float | None = None   # value given by a later report, when it changed the past
    reviewed: dict | None = None    # decision of a person: value, name, date

    @property
    def accepted(self) -> bool:
        return bool(self.witnesses) and not self.doubts


def judge(facts: list[Fact], tables: dict[str, Table], units: dict[str, float], unit_is_known: bool = True) -> dict[tuple[str, int], Verdict]:
    """Checks that need one report only."""
    verdicts = {(f.field, f.year): Verdict(f) for f in facts}
    grain = grain_of(facts, units)
    sums = {(s, y): add_up(t, y, signs_are_free=s == "income") for s, t in tables.items() for y in t.years}
    rows = {(s, r.page, r.label): i for s, t in tables.items() for i, r in enumerate(t.rows)}
    for (_, year), v in verdicts.items():
        for statement in tables:
            index = rows.get((statement, v.fact.page, v.fact.label))
            total = sums.get((statement, year), {}).get(index)
            if total is not None and _is_cell(tables[statement].rows[index], year, v.fact, units[statement]):
                v.witnesses.append(f"adds up to: {total}")
                break
    for (name, year), v in verdicts.items():
        if rivals(name, tables[fields()[name].statement].rows, year) > 0:
            v.doubts.append("another line has the same kind of name and another figure")
    by_year: dict[int, dict[str, float]] = defaultdict(dict)
    for (name, year), v in verdicts.items():
        by_year[year][name] = v.fact.value
    for year, values in by_year.items():
        for rule in RULES:
            if len({(verdicts[n, year].fact.page, verdicts[n, year].fact.box) for n in rule.fields if n in values}) < len(rule.fields):
                continue                                             # two names for one printed figure: it cannot confirm itself
            result = holds(rule, values, grain)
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
            if min(a, b) > 20 * grain and max(a, b) / min(a, b) > limit and "adds up" not in " ".join(verdicts[name, after].witnesses):
                verdicts[name, after].doubts.append(f"moved more than {limit} times in one year")
    for year, values in by_year.items():
        if all(n in values for n in ("pretax_income", "income_tax", "net_income_total")) and values["income_tax"]:
            before, tax, after = values["pretax_income"], values["income_tax"], values["net_income_total"]
            if not close(before - tax, after, grain) and close(before + tax, after, grain):
                verdicts["income_tax", year].doubts.append("the sign of the tax does not fit net income")
        if values.get("equity_total") and values.get("equity_total") == values.get("liabilities_and_equity"):
            verdicts["equity_total", year].doubts.append("equity cannot be equal to the whole balance sheet")
    odd = _odd_units(units)
    for (name, _), v in verdicts.items():
        if fields()[name].statement in odd:
            v.doubts.append("the unit of this statement is not the one of the others")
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


def grain_of(facts: list[Fact], units: dict[str, float]) -> float:
    """The last printed digit of a report: 1 million, or 100,000 when it prints 1,234.5 millions."""
    digits = max((len(m.group(1)) for f in facts if (m := re.search(r"[.,](\d{1,2})\)?$", f.printed))), default=0)
    return max(units.values(), default=1.0) * 10.0**-digits


def _odd_units(units: dict[str, float]) -> set[str]:
    """A company uses one unit for its three statements. If one differs, it is suspect; if two agree, they are right."""
    if len(set(units.values())) < 2:
        return set()
    usual = max(set(units.values()), key=list(units.values()).count)
    return {s for s, u in units.items() if u != usual} if len(units) > 2 else set(units)


def _scale_apart(a: float, b: float) -> bool:
    """One amount is about 1,000 or 1,000,000 times the other."""
    a, b = sorted((abs(a), abs(b)))
    return a > 0 and any(0.7 < b / a / k < 1.4 for k in (1e3, 1e6))


def _is_cell(row, year: int, fact: Fact, unit: float) -> bool:
    cell = row.cells.get(year)
    return cell is not None and close(abs(cell.value * unit), abs(fact.value), unit, 0)


def compare(older: dict, newer: dict, grain: float) -> None:
    """The next report prints the same year again. Equal: one more witness. Different: a restatement, or a mistake.

    Companies do restate the past, and then both reports are right. But when the figures of a statement match those of another year, or
    are far from everything the other report says, the columns or the table may be wrong: everything in it goes to a person.
    """
    shared = [k for k in older if k in newer]
    same = {k: close(older[k].fact.value, newer[k].fact.value, grain, 0.5) for k in shared}
    suspect = {s: _columns_moved(s, older, newer, shared, same, grain) for s in {fields()[k[0]].statement for k in shared}}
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
        if suspect[statement]:
            for side in (a, b):
                side.doubts.append("this statement does not match the one of another report")


def _columns_moved(statement: str, older: dict, newer: dict, shared, same: dict, grain: float) -> bool:
    """Are the columns shifted by a year, or is one of the two tables not the right statement?"""
    keys = [k for k in shared if fields()[k[0]].statement == statement and older[k].fact.value]
    if len(keys) < 4:
        return False
    right = sum(same[k] for k in keys)
    for step in (-1, 1):
        moved = sum((n, y + step) in newer and close(older[n, y].fact.value, newer[n, y + step].fact.value, grain, 0.5) for n, y in keys)
        if moved > right:
            return True
    gaps = sorted(abs(newer[k].fact.value / older[k].fact.value - 1) for k in keys)
    return right < len(keys) / 2 and gaps[len(gaps) // 2] > 0.4
