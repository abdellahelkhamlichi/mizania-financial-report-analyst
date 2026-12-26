"""What the checked figures say about a company: ratios, Altman's Z'', probability of distress. Every number keeps its formula."""

from __future__ import annotations

import pickle
from functools import lru_cache

import numpy as np

from mizania.ask.plan import Answer, compute
from mizania.ask.planner import DIO, DPO, DSO, EBITDA
from mizania.check.decide import Verdict
from mizania.config import ROOT

METRICS = {
    "growth": ({"en": "Revenue growth", "fr": "Croissance du chiffre d'affaires"}, "growth(revenue[P], revenue[Y])", "percent"),
    "gross_margin": ({"en": "Gross margin", "fr": "Marge brute"}, "gross_profit[Y] / revenue[Y]", "percent"),
    "ebitda_margin": ({"en": "EBITDA margin", "fr": "Marge d'EBITDA"}, f"{EBITDA} / revenue[Y]", "percent"),
    "operating_margin": ({"en": "Operating margin", "fr": "Marge opérationnelle"}, "operating_income[Y] / revenue[Y]", "percent"),
    "net_margin": ({"en": "Net margin", "fr": "Marge nette"}, "net_income[Y] / revenue[Y]", "percent"),
    "roe": ({"en": "Return on equity", "fr": "Rentabilité des capitaux propres"}, "net_income[Y] / avg(equity_parent[P], equity_parent[Y])", "percent"),
    "roa": ({"en": "Return on assets", "fr": "Rentabilité de l'actif"}, "net_income[Y] / avg(total_assets[P], total_assets[Y])", "percent"),
    "current_ratio": ({"en": "Current ratio", "fr": "Liquidité générale"}, "current_assets[Y] / current_liabilities[Y]", "ratio"),
    "interest_cover": ({"en": "Interest cover", "fr": "Couverture des intérêts"}, "operating_income[Y] / interest_expense[Y]", "ratio"),
    "debt_ebitda": ({"en": "Long-term debt less cash, over EBITDA", "fr": "Dette à long terme nette de trésorerie, sur EBITDA"},
                    f"(long_term_debt[Y] - cash[Y]) / {EBITDA}", "ratio"),
    "dio": ({"en": "Days of inventory", "fr": "Rotation des stocks (jours)"}, DIO, "days"),
    "dso": ({"en": "Days to be paid", "fr": "Délai clients (jours)"}, DSO, "days"),
    "dpo": ({"en": "Days to pay suppliers", "fr": "Délai fournisseurs (jours)"}, DPO, "days"),
    "fcf": ({"en": "Free cash flow", "fr": "Flux de trésorerie disponible"}, "operating_cash_flow[Y] - capex[Y]", "money"),
    "capex_share": ({"en": "Investment, share of revenue", "fr": "Investissements, part du chiffre d'affaires"}, "capex[Y] / revenue[Y]", "percent"),
    "payout": ({"en": "Dividends, share of net income", "fr": "Dividendes, part du résultat net"}, "dividends[Y] / net_income[Y]", "percent"),
}
LIABILITIES = "(liabilities_and_equity[Y] - equity_total[Y])"
ALTMAN = (f"6.56 * (current_assets[Y] - current_liabilities[Y]) / total_assets[Y] + 3.26 * retained_earnings[Y] / total_assets[Y]"
          f" + 6.72 * operating_income[Y] / total_assets[Y] + 1.05 * equity_total[Y] / {LIABILITIES}")
Facts = dict[tuple[str, int], Verdict]


def at(formula: str, year: int) -> str:
    return formula.replace("[Y]", f"[{year}]").replace("[P]", f"[{year - 1}]")


POSITIVE = {"roe": "avg(equity_parent[P], equity_parent[Y])", "debt_ebitda": EBITDA, "payout": "net_income[Y]"}


def _means_something(name: str, year: int, facts: Facts) -> bool:
    """A loss divided by a negative equity gives a fine-looking return. Such a ratio is not shown."""
    below = compute(at(POSITIVE[name], year), facts) if name in POSITIVE else None
    return below is None or (below.value or 0) > 0


def ratios(facts: Facts) -> dict[str, dict[int, Answer]]:
    """Every ratio for every year where its figures exist."""
    years = sorted({y for _, y in facts})
    out: dict[str, dict[int, Answer]] = {}
    for name, (_, formula, unit) in METRICS.items():
        answers = {y: compute(at(formula, y), facts, unit) for y in years}
        kept = {y: a for y, a in answers.items() if a.value is not None and _means_something(name, y, facts)}
        if kept:
            out[name] = kept
    return out


def altman(facts: Facts, year: int) -> tuple[Answer, str]:
    """Z'' and its zone. Not for banks and insurers."""
    formula = at(ALTMAN, year)
    if ("operating_income", year) not in facts:                      # some companies do not print it: income before taxes plus interest
        formula = formula.replace(f"operating_income[{year}]", at("(pretax_income[Y] + interest_expense[Y])", year))
    answer = compute(formula, facts, "ratio")
    zone = "unknown" if answer.value is None else "safe" if answer.value > 2.60 else "grey" if answer.value > 1.10 else "danger"
    return answer, zone


@lru_cache
def _model():
    import lightgbm as lgb

    path = ROOT / "artifacts" / "models" / "distress.pkl"
    if not path.exists():
        return None
    saved = pickle.loads(path.read_bytes())
    return {"booster": lgb.Booster(model_str=saved["booster"]), "scale": saved["scale"]}


def distress(facts: Facts, year: int) -> dict | None:
    """Probability of failure in the following year, from the model trained on listed American companies. None if a figure is missing."""
    import pandas as pd

    from mizania.analysis.distress import FEATURES, RATIOS, predict
    from mizania.analysis.distress import ratios as model_ratios

    model = _model()
    if model is None:
        return None
    rows = {}
    for y in (year - 1, year):
        value = {n: facts[n, y].fact.value / 1e6 if (n, y) in facts else None for n in (
            "current_assets", "total_assets", "long_term_debt", "depreciation", "operating_income", "current_liabilities", "net_income",
            "retained_earnings", "revenue", "inventories", "receivables")}
        whole, own = facts.get(("liabilities_and_equity", y)), facts.get(("equity_total", y))
        value["total_liabilities"] = (whole.fact.value - own.fact.value) / 1e6 if whole and own else None
        value["ebit"] = value.pop("operating_income")
        before, interest = facts.get(("pretax_income", y)), facts.get(("interest_expense", y))
        if value["ebit"] is None and before and interest:
            value["ebit"] = (before.fact.value + interest.fact.value) / 1e6
        for optional in ("long_term_debt", "inventories", "receivables", "depreciation"):
            value[optional] = value[optional] or 0.0                 # a line that a company does not print is a line it does not have
        rows[y] = value
    needed = [k for k, v in rows[year].items() if v is None]
    if needed:
        return {"probability": None, "missing": needed}
    table = pd.DataFrame([rows[year - 1], rows[year]], index=[year - 1, year]).astype(float)
    r = model_ratios(table)
    for name in FEATURES[len(RATIOS):]:
        r[name] = r[name[2:]] - r[name[2:]].shift(1)
    return {"probability": float(np.asarray(predict(model, r.loc[[year]]))[0]), "missing": []}
