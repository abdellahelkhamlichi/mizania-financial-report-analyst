"""A question becomes a small formula over checked figures. Code computes it; no model ever does.

    capex[2018] / revenue[2018]
    365 * avg(payables[2016], payables[2017]) / (cost_of_revenue[2017] + inventories[2017] - inventories[2016])

A formula can only name fields and years, use + - * / and the functions avg, abs, growth and cagr. Nothing else is accepted.
"""

from __future__ import annotations

import ast
import operator
from collections.abc import Callable
from dataclasses import dataclass, field

from mizania.check.decide import Verdict
from mizania.config import fields

UNITS = ("ratio", "percent", "days", "money")
OPERATIONS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
FUNCTIONS: dict[str, Callable] = {
    "avg": lambda *v: sum(v) / len(v),
    "abs": abs,
    "growth": lambda old, new: (new - old) / abs(old),
    "cagr": lambda old, new, years: (new / old) ** (1 / years) - 1,
}


class BadPlan(ValueError):
    """The formula is not in the language."""


@dataclass
class Answer:
    status: str                             # answered | to review | absent | refused
    value: float | None = None
    unit: str = "ratio"
    formula: str = ""
    used: list[Verdict] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    note: str = ""


def names(formula: str) -> set[tuple[str, int]]:
    """The figures a formula needs. Raises BadPlan if anything else than the language is found."""
    found: dict[tuple[str, int], float] = {}
    try:
        _walk(_parse(formula), lambda name, year: found.setdefault((name, year), 1.37 + 0.61 * len(found)))        # any values: only names matter
    except ZeroDivisionError:
        raise BadPlan("this formula divides by zero") from None
    return set(found)


def compute(formula: str, facts: dict[tuple[str, int], Verdict], unit: str = "ratio") -> Answer:
    """Run a formula on checked figures. A missing figure gives 'absent'; a doubtful one gives 'to review'."""
    try:
        needed = names(formula)
    except BadPlan as error:
        return Answer("refused", unit=unit, formula=formula, note=str(error))
    missing = sorted(f"{fields()[n].names['en']} {y}" for n, y in needed if (n, y) not in facts)
    if missing:
        return Answer("absent", unit=unit, formula=formula, missing=missing, note="not printed in the statements of this report")
    used = [facts[k] for k in sorted(needed, key=lambda k: (k[1], k[0]))]
    try:
        value = _walk(_parse(formula), lambda name, year: facts[name, year].fact.value)
    except ZeroDivisionError:
        return Answer("absent", unit=unit, formula=formula, used=used, note="division by zero")
    doubtful = [v for v in used if not v.accepted]
    note = "; ".join(sorted({d for v in doubtful for d in (v.doubts or ["no witness"])}))
    return Answer("to review" if doubtful else "answered", value * (100 if unit == "percent" else 1), unit, formula, used, note=note)


def _parse(formula: str) -> ast.expr:
    try:
        return ast.parse(formula, mode="eval").body
    except SyntaxError as error:
        raise BadPlan("this is not a formula") from error


def _walk(node: ast.expr, look: Callable[[str, int], float]) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATIONS:
        return OPERATIONS[type(node.op)](_walk(node.left, look), _walk(node.right, look))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_walk(node.operand, look)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS and node.args and not node.keywords:
        values = [_walk(a, look) for a in node.args]
        try:
            return FUNCTIONS[node.func.id](*values)
        except TypeError as error:
            raise BadPlan(f"{node.func.id}: wrong number of values") from error
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and isinstance(node.slice, ast.Constant):
        name, year = node.value.id, node.slice.value
        if name not in fields():
            raise BadPlan(f"unknown field: {name}")
        if not isinstance(year, int) or not 1990 <= year <= 2100:
            raise BadPlan("a year is expected between brackets")
        return look(name, year)
    raise BadPlan("only fields, years, + - * / and avg, abs, growth, cagr are allowed")
