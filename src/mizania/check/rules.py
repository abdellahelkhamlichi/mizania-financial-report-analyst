"""Accounting rules that must hold inside one report. A rule that holds is a witness for every figure in it."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from mizania.config import settings


@dataclass(frozen=True)
class Rule:
    name: str
    fields: tuple[str, ...]
    gap: Callable[[dict[str, float]], float]
    hard: bool                      # a hard rule cannot fail in a correct reading; a soft one can (minority interests, other items)
    says: str


def _sum_of(*names):
    return lambda f: sum(f[n] for n in names)


RULES = (
    Rule("balance", ("total_assets", "liabilities_and_equity"), lambda f: f["total_assets"] - f["liabilities_and_equity"], True,
         "Total assets equal liabilities plus equity"),
    Rule("parts_of_balance", ("total_assets", "total_liabilities", "equity_total"),
         lambda f: min((f["total_assets"] - f["total_liabilities"] - f["equity_total"] - x for x in (0, f.get("mezzanine", 0))), key=abs), False,
         "Total assets equal total liabilities plus total equity"),
    Rule("gross_profit", ("revenue", "cost_of_revenue", "gross_profit"),
         lambda f: f["revenue"] - abs(f["cost_of_revenue"]) - f["gross_profit"], False, "Revenue minus cost of revenue gives gross profit"),
    Rule("equity", ("equity_parent", "noncontrolling", "equity_total"), _sum_of("equity_parent", "noncontrolling"), False,
         "Shareholders' equity plus minority interests gives total equity"),
    Rule("net_income", ("pretax_income", "income_tax", "net_income_total"),
         lambda f: min((f["pretax_income"] - s * f["income_tax"] - f["net_income_total"] for s in (1, -1)), key=abs), False,
         "Income before taxes minus tax gives net income"),
    Rule("cash_flows", ("operating_cash_flow", "investing_cash_flow", "financing_cash_flow", "net_change_cash"),
         lambda f: f["operating_cash_flow"] + f["investing_cash_flow"] + f["financing_cash_flow"] + f.get("fx_effect", 0) - f["net_change_cash"],
         False, "The three cash flows add up to the change in cash"),
    Rule("cash_roll", ("cash_begin", "net_change_cash", "cash_end"), lambda f: f["cash_begin"] + f["net_change_cash"] - f["cash_end"], False,
         "Opening cash plus the change gives closing cash"),
    Rule("same_net_income", ("net_income_total", "net_income_cash_flow"), lambda f: f["net_income_total"] - f["net_income_cash_flow"], False,
         "Net income is the same in the income and cash flow statements"),
    Rule("same_cash", ("cash", "cash_end"), lambda f: f["cash"] - f["cash_end"], False,
         "Cash is the same in the balance sheet and the cash flow statement"),
)

# The left amount can never exceed the right one.
ORDER = (("current_assets", "total_assets"), ("cash", "current_assets"), ("inventories", "current_assets"), ("receivables", "current_assets"),
         ("goodwill", "total_assets"), ("ppe_net", "total_assets"), ("current_liabilities", "liabilities_and_equity"),
         ("total_liabilities", "liabilities_and_equity"), ("gross_profit", "revenue"),
         ("cost_of_revenue", "revenue"), ("payables", "current_liabilities"))


def close(a: float, b: float, unit: float) -> bool:
    """Equal up to rounding: a relative gap, or two units of the last printed digit."""
    return abs(a - b) <= max(settings()["checks"]["rounding"] * max(abs(a), abs(b)), 2.01 * unit)


def holds(rule: Rule, values: dict[str, float], unit: float) -> bool | None:
    """True, False, or None when a figure is missing."""
    if any(name not in values for name in rule.fields):
        return None
    if rule.name == "equity":
        return close(rule.gap(values), values["equity_total"], unit)
    size = max(abs(values[n]) for n in rule.fields)
    return abs(rule.gap(values)) <= max(settings()["checks"]["rounding"] * size, 2.01 * unit * max(1, len(rule.fields) - 1))
