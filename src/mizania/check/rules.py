"""Accounting rules that must hold inside one report. A rule that holds is a witness for every figure in it."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    name: str
    fields: tuple[str, ...]
    gap: Callable[[dict[str, float]], float]
    hard: bool                      # a hard rule fails in fewer than 3 clean readings out of 100; a soft one often has good reasons to fail
    says: str
    slack: int = 1                  # how many last digits the rounding of each line may cost


RULES = (
    Rule("balance", ("total_assets", "liabilities_and_equity"), lambda f: f["total_assets"] - f["liabilities_and_equity"], True,
         "Total assets equal liabilities plus equity", 0),
    Rule("parts_of_balance", ("total_assets", "total_liabilities", "equity_total"),
         lambda f: min((f["total_assets"] - f["total_liabilities"] - f["equity_total"] - x for x in (0, f.get("mezzanine", 0))), key=abs), True,
         "Total assets equal total liabilities plus total equity"),
    Rule("gross_profit", ("revenue", "cost_of_revenue", "gross_profit"),
         lambda f: f["revenue"] - abs(f["cost_of_revenue"]) - f["gross_profit"], True, "Revenue minus cost of revenue gives gross profit"),
    Rule("equity", ("equity_parent", "noncontrolling", "equity_total"),
         lambda f: f["equity_parent"] + f["noncontrolling"] - f["equity_total"], True,
         "Shareholders' equity plus minority interests gives total equity"),
    Rule("net_income", ("pretax_income", "income_tax", "net_income_total"),
         lambda f: f["pretax_income"] - f["income_tax"] - f["net_income_total"], False,
         "Income before taxes minus tax gives net income"),
    Rule("cash_flows", ("operating_cash_flow", "investing_cash_flow", "financing_cash_flow", "net_change_cash"),
         lambda f: f["operating_cash_flow"] + f["investing_cash_flow"] + f["financing_cash_flow"] + f.get("fx_effect", 0) - f["net_change_cash"],
         False, "The three cash flows add up to the change in cash", 2),
    Rule("cash_roll", ("cash_begin", "net_change_cash", "cash_end"), lambda f: f["cash_begin"] + f["net_change_cash"] - f["cash_end"], False,
         "Opening cash plus the change gives closing cash"),
    Rule("same_net_income", ("net_income_total", "net_income_cash_flow"), lambda f: f["net_income_total"] - f["net_income_cash_flow"], True,
         "Net income is the same in the income and cash flow statements", 0),
    Rule("same_cash", ("cash", "cash_end"), lambda f: f["cash"] - f["cash_end"], False,
         "Cash is the same in the balance sheet and the cash flow statement", 0),
)

# The left amount can never exceed the right one.
ORDER = (("current_assets", "total_assets"), ("cash", "current_assets"), ("inventories", "current_assets"), ("receivables", "current_assets"),
         ("goodwill", "total_assets"), ("ppe_net", "total_assets"), ("current_liabilities", "liabilities_and_equity"),
         ("gross_profit", "revenue"),
         ("cost_of_revenue", "revenue"), ("payables", "current_liabilities"))


def close(a: float, b: float, grain: float, slack: float = 1) -> bool:
    """Equal up to rounding. `grain` is the last printed digit: 1 million in most reports, 1,000 or 100,000 in others."""
    return abs(a - b) <= (slack + 0.01) * grain


def holds(rule: Rule, values: dict[str, float], grain: float) -> bool | None:
    """True, False, or None when a figure is missing."""
    if any(name not in values for name in rule.fields):
        return None
    return close(rule.gap(values), 0.0, grain, rule.slack)
