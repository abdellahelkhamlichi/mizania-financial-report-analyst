"""Turn a question into a formula. Three ways: known ratios recognised by their name, a language model, or the user's own formula."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from mizania.ask.plan import BadPlan, names
from mizania.config import ROOT, fields
from mizania.documents.pages import squash
from mizania.llm.client import Model, read_json

DPO = "365 * avg(payables[P], payables[Y]) / (cost_of_revenue[Y] + inventories[Y] - inventories[P])"
DIO = "365 * avg(inventories[P], inventories[Y]) / cost_of_revenue[Y]"
DSO = "365 * avg(receivables[P], receivables[Y]) / revenue[Y]"
EBITDA = "(operating_income[Y] + depreciation[Y])"

# name of the ratio (letters only) -> formula for year Y (P is the year before), unit. The first name found in the question wins.
RATIOS: list[tuple[str, str, str]] = [
    (r"cashconversioncycle|cycledeconversion", f"{DIO} + {DSO} - {DPO}", "days"),
    (r"dayspayable|delaifournisseur", DPO, "days"),
    (r"daysinventory|daysofinventory|rotationdesstocksenjours", DIO, "days"),
    (r"dayssales|daysofsales|delaiclient", DSO, "days"),
    (r"fixedassetturnover", "revenue[Y] / avg(ppe_net[P], ppe_net[Y])", "ratio"),
    (r"inventoryturnover|rotationdesstocks", "cost_of_revenue[Y] / avg(inventories[P], inventories[Y])", "ratio"),
    (r"assetturnover|rotationdelactif", "revenue[Y] / avg(total_assets[P], total_assets[Y])", "ratio"),
    (r"returnonassets|roa(?![a-z])|rentabilitedelactif", "net_income[Y] / avg(total_assets[P], total_assets[Y])", "ratio"),
    (r"returnonequity|rentabilitedescapitauxpropres", "net_income[Y] / avg(equity_parent[P], equity_parent[Y])", "ratio"),
    (r"operatingcashflowratio", "operating_cash_flow[Y] / current_liabilities[Y]", "ratio"),
    (r"networkingcapital|fondsderoulement", "current_assets[Y] - current_liabilities[Y]", "money"),
    (r"workingcapitalratio|currentratio|liquiditegenerale", "current_assets[Y] / current_liabilities[Y]", "ratio"),
    (r"freecashflow|fluxdetresoreriedisponible", "operating_cash_flow[Y] - capex[Y]", "money"),
    (r"retentionratio", "1 - dividends[Y] / net_income[Y]", "ratio"),
    (r"payoutratio|tauxdedistribution", "dividends[Y] / net_income[Y]", "ratio"),
    (r"interestcover|couverturedesinterets", "operating_income[Y] / interest_expense[Y]", "ratio"),
    (r"netdebt|dettenette", "long_term_debt[Y] - cash[Y]", "money"),
    (r"ebitda.{0,30}lesscapex", f"{EBITDA} - capex[Y]", "money"),
    (r"ebitda.{0,12}margin|margedebitda", f"{EBITDA} / revenue[Y]", "percent"),
    (r"ebitda", EBITDA, "money"),
    (r"grossmargin|margebrute", "gross_profit[Y] / revenue[Y]", "percent"),
    (r"operatingincome.{0,4}margin|operatingmargin|margeoperationnelle", "operating_income[Y] / revenue[Y]", "percent"),
    (r"netprofitmargin|netmargin|margenette", "net_income[Y] / revenue[Y]", "percent"),
    (r"(capex|capitalexpenditures?).{0,12}(as)?a?ofrevenue", "capex[Y] / revenue[Y]", "percent"),
    (r"(cogs|costofgoodssold).{0,12}(margin|ofrevenue)", "cost_of_revenue[Y] / revenue[Y]", "percent"),
    (r"depreciation.{0,60}margin", "depreciation[Y] / revenue[Y]", "percent"),
]
WORDS: list[tuple[str, str]] = [
    (r"capex|capitalexpenditure|investissementscorporels", "capex"), (r"cogs|costofgoodssold|costofsales|coutdesventes", "cost_of_revenue"),
    (r"ppne|ppe|propertyplant|immobilisationscorporelles", "ppe_net"), (r"depreciation|amortissements", "depreciation"),
    (r"cashflowfromoperat|cashfromoperat|operatingcashflow|fluxdexploitation", "operating_cash_flow"),
    (r"dividends?|dividendes?", "dividends"), (r"operatingincome|resultatdexploitation|resultatoperationnel", "operating_income"),
    (r"netincome|netprofit|netearnings|resultatnet|benefice", "net_income"), (r"inventor|stocks", "inventories"),
    (r"netar(?![a-z])|receivable|creances", "receivables"), (r"accountspayable|dettesfournisseurs", "payables"),
    (r"totalcurrentassets|actifcourant", "current_assets"), (r"totalcurrentliabilities|passifcourant", "current_liabilities"),
    (r"totalassets|totalactif|totaldelactif", "total_assets"), (r"totalliabilities|totaldesdettes", "total_liabilities"),
    (r"longtermdebt|dettealongterme", "long_term_debt"), (r"goodwill|ecartdacquisition", "goodwill"),
    (r"shareholdersequity|stockholdersequity|capitauxpropres", "equity_total"), (r"grossprofit|margebrute", "gross_profit"),
    (r"researchanddevelopment|recherche", "research"), (r"interestexpense|chargesdinterets", "interest_expense"),
    (r"incometax|impot", "income_tax"), (r"revenue|netsales|totalsales|chiffredaffaires|ventes", "revenue"),
    (r"cashandcashequivalents|tresorerie", "cash"),
]
YEARS = re.compile(r"(?:FY|\b)(20\d\d)\b")
BEYOND = re.compile(r"\b(will|forecast|predict|expect|next year|should i|buy|sell|target price|pr[ée]vision|acheter|vendre|prochaine|"
                    r"compared? (?:with|to)|versus|vs\.?|than its|compar[ée]e? (?:avec|[àa]))\b", re.I)


@dataclass(frozen=True)
class Plan:
    formula: str
    unit: str
    by: str


def recognise(question: str, latest: int | None = None) -> Plan | None:
    """Known ratios and lines, by their names. None when the question is about something else: better no answer than a wrong one."""
    question = re.sub(r"\bBest Buy\b", "the company", re.sub(r"\bAR\b", "accounts receivable", question))
    if BEYOND.search(question):
        return None
    asked = squash(question.split("defined as")[0]) if "defined as" in question else squash(question)
    years = sorted({int(y) for y in YEARS.findall(question)}) or ([latest] if latest else [])
    if not years:
        return None
    first, last = years[0], years[-1]
    found = next(((f, u) for name, f, u in RATIOS if re.search(name, asked)), None)
    if found is None:
        line = next((f for name, f in WORDS if re.search(name, asked)), None)
        if line is None:
            return None
        found = (f"{line}[Y]", "money")
    formula, unit = found

    def at(year: int) -> str:
        return formula.replace("[Y]", f"[{year}]").replace("[P]", f"[{year - 1}]")

    if re.search(r"cagr|croissanceannuelle", asked) and first < last:
        return Plan(f"cagr({at(first)}, {at(last)}, {last - first})", "percent", "known ratios")
    if re.search(r"growth|yearoveryear|changeinun?adjusted|croissance|evolution|change", asked) and first < last:
        if unit == "percent":
            return Plan(f"{at(last)} - {at(first)}", "percent", "known ratios")
        return Plan(f"growth({at(first)}, {at(last)})", "percent", "known ratios")
    if re.search(r"average|moyenne", asked) and re.search(r"\d\s*-?\s*year|ann[ée]es|three year", question) and first < last:
        return Plan(f"avg({', '.join(at(y) for y in range(first, last + 1))})", unit, "known ratios")
    return Plan(at(last), unit, "known ratios")


SCHEMA = {"type": "object", "required": ["formula", "unit"], "properties": {
    "formula": {"type": ["string", "null"]}, "unit": {"type": "string", "enum": ["ratio", "percent", "days", "money"]}}}


def ask_model(model: Model, question: str, years: list[int]) -> Plan | None:
    """The model sees the question and the names of the fields, never a figure. What it returns must pass `fits`."""
    known = "\n".join(f"{n}: {f.names['en']}" for n, f in fields().items())
    user = f"Fields:\n{known}\n\nYears printed in the report: {', '.join(map(str, years))}\n\nQuestion: {question}"
    answer = read_json(model.complete((ROOT / "prompts" / "plan.md").read_text(), user, SCHEMA))
    if not isinstance(answer, dict) or not answer.get("formula"):
        return None
    plan = Plan(str(answer["formula"]), answer.get("unit") if answer.get("unit") in ("ratio", "percent", "days", "money") else "ratio", model.name)
    return plan if fits(question, plan) else None


def fits(question: str, plan: Plan) -> bool:
    """A formula must talk about the question: every year is in it or just before, and at least one field is named by it or by a known ratio."""
    try:
        used = names(plan.formula)
    except BadPlan:
        return False
    years = {int(y) for y in YEARS.findall(question)}
    if years and not all(min(years) - 1 <= y <= max(years) for _, y in used):
        return False
    asked = squash(question)
    named = {f for name, f in WORDS if re.search(name, asked)}
    for name, formula, _ in RATIOS:
        if re.search(name, asked):
            named |= set(re.findall(r"([a-z_]+)\[", formula))
    return bool(used) and {n for n, _ in used} <= named


def recorded(identifier: str) -> Plan:
    plan = json.loads((ROOT / "data" / "financebench_plans.json").read_text())["plans"][identifier]
    return Plan(plan["formula"], plan["unit"], "written by an assistant")
