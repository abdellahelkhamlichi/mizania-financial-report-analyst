"""A short note in French or English. Sentences hold names of figures, never figures; code puts the figures in at the very end.

A language model may rewrite the sentences. It receives them with the names in double braces, and its text is thrown away if it
contains a digit or a name that was not given to it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from mizania.analysis.profile import METRICS, Facts, altman, distress, ratios
from mizania.config import ROOT, fields
from mizania.llm.client import Model

HOLE = re.compile(r"\{\{([a-z_]+)\}\}")
TEXT = {
    "size": {"en": "In {{year}}, the company sold for {{revenue}}, {{growth_word}} {{growth}} from the year before.",
             "fr": "En {{year}}, l'entreprise a vendu pour {{revenue}}, {{growth_word}} {{growth}} par rapport à l'année d'avant."},
    "margin": {"en": "Operating income is {{operating_margin}} of sales, against {{operating_margin_before}} one year earlier.",
               "fr": "Le résultat opérationnel représente {{operating_margin}} des ventes, contre {{operating_margin_before}} un an plus tôt."},
    "net": {"en": "Net income is {{net_income}}, and cash from operations {{operating_cash_flow}}.",
            "fr": "Le résultat net est de {{net_income}} et la trésorerie d'exploitation de {{operating_cash_flow}}."},
    "gap": {"en": "Cash from operations is lower than net income: profits are not all collected yet.",
            "fr": "La trésorerie d'exploitation est inférieure au résultat net : les bénéfices ne sont pas tous encaissés."},
    "liquidity": {"en": "Short-term assets cover short-term debts {{current_ratio}} times.",
                  "fr": "L'actif à court terme couvre {{current_ratio}} fois les dettes à court terme."},
    "tight": {"en": "This is below one: the company relies on its suppliers, its cash inflows or its banks to pay what falls due.",
              "fr": "C'est moins de un : l'entreprise compte sur ses fournisseurs, ses encaissements ou ses banques pour payer ce qui arrive à échéance."},
    "invest": {"en": "After {{capex}} of investment, free cash flow is {{fcf}}.",
               "fr": "Après {{capex}} d'investissements, le flux de trésorerie disponible est de {{fcf}}."},
    "safe": {"en": "Altman's Z'' is {{z}}, in the safe zone.", "fr": "Le score Z'' d'Altman est de {{z}}, dans la zone sûre."},
    "grey": {"en": "Altman's Z'' is {{z}}, in the grey zone: neither safe nor in danger.",
             "fr": "Le score Z'' d'Altman est de {{z}}, dans la zone grise : ni sûre, ni en danger."},
    "danger": {"en": "Altman's Z'' is {{z}}, below its alert level. This score often raises an alarm for utilities, telecoms and airlines that are doing "
                     "well, so read it with the rest.",
               "fr": "Le score Z'' d'Altman est de {{z}}, sous son seuil d'alerte. Ce score sonne souvent pour des services publics, des télécoms ou des "
                     "compagnies aériennes en bonne santé : à lire avec le reste."},
    "review": {"en": "In this report, {{waiting}} figures of the year still wait for a person.",
               "fr": "Dans ce rapport, {{waiting}} chiffres de l'année attendent encore une personne."},
}
UP = {"en": ("up", "down"), "fr": ("en hausse de", "en baisse de")}


@dataclass
class Note:
    sentences: list[str]                    # with holes
    values: dict[str, str]
    sources: dict[str, list]                # hole -> figures used

    def text(self, sentences: list[str] | None = None) -> str:
        return " ".join(HOLE.sub(lambda m: self.values[m.group(1)], s) for s in sentences or self.sentences)


def money(value: float, lang: str, currency: str = "") -> str:
    size = abs(value)
    scale, word = (1e9, {"en": "billion", "fr": "milliards"}) if size >= 1e9 else (1e6, {"en": "million", "fr": "millions"})
    text = f"{value / scale:,.1f}"
    if lang == "fr":
        text = text.replace(",", "\u202f").replace(".", ",")
        if size / scale < 2:                                         # 1,3 milliard, 2,1 milliards
            word = {"fr": word["fr"][:-1]}
    return f"{text} {word[lang]}{' ' + currency if currency else ''}"


def shown(value: float, unit: str, lang: str) -> str:
    if unit == "money":
        return money(value, lang)
    text = f"{value:,.1f}%" if unit == "percent" else f"{value:,.0f}" if unit == "days" else f"{value:,.2f}"
    return text.replace(",", "\u202f").replace(".", ",").replace("%", " %") if lang == "fr" else text


def build(facts: Facts, lang: str = "en", currency: str = "") -> Note | None:
    """Choose the sentences that the available figures allow."""
    years = sorted({y for n, y in facts if n == "revenue"})
    if not years:
        return None
    year = years[-1]
    table = ratios(facts)
    values, sources, chosen = {"year": str(year)}, {}, []

    def put(hole: str, value: float, unit: str, used) -> None:
        doubt = {"en": " (to check)", "fr": " (à vérifier)"}[lang] if any(not v.accepted for v in used) else ""
        values[hole] = (money(value, lang, currency) if unit == "money" else shown(value, unit, lang)) + doubt
        sources[hole] = list(used)

    for name in ("revenue", "net_income", "operating_cash_flow", "capex"):
        if (name, year) in facts:
            put(name, facts[name, year].fact.value, "money", [facts[name, year]])
    for name, answers in table.items():
        if year in answers:
            put(name, answers[year].value, METRICS[name][2], answers[year].used)
        if year - 1 in answers:
            put(f"{name}_before", answers[year - 1].value, METRICS[name][2], answers[year - 1].used)
    if "growth" in values:
        change = table["growth"][year].value
        put("growth", abs(change), "percent", table["growth"][year].used)
        values["growth_word"] = UP[lang][change < 0]
        chosen.append("size")
    if {"operating_margin", "operating_margin_before"} <= values.keys():
        chosen.append("margin")
    if {"net_income", "operating_cash_flow"} <= values.keys():
        chosen.append("net")
        if 0 < facts["operating_cash_flow", year].fact.value < facts["net_income", year].fact.value:
            chosen.append("gap")
    if "current_ratio" in values:
        chosen.append("liquidity")
        if table["current_ratio"][year].value < 1:
            chosen.append("tight")
    if {"capex", "fcf"} <= values.keys():
        chosen.append("invest")
    score, zone = altman(facts, year)
    if score.value is not None:
        put("z", score.value, "ratio", score.used)
        chosen.append(zone)
    waiting = sum(not v.accepted for (_, y), v in facts.items() if y == year)
    if waiting:
        values["waiting"] = str(waiting)
        chosen.append("review")
    return Note([TEXT[c][lang] for c in chosen], values, sources)


def allowed(text: str, note: Note) -> bool:
    """No digit, no unknown name, and nothing forgotten."""
    holes = set(HOLE.findall(text))
    return not re.search(r"\d", text) and holes == set(HOLE.findall(" ".join(note.sentences))) and "{" not in HOLE.sub("", text)


def rewrite(note: Note, model: Model) -> tuple[str, bool]:
    """Better style from a model, if it respects the rules. Otherwise the plain sentences."""
    answer = model.complete((ROOT / "prompts" / "note.md").read_text(), "\n".join(note.sentences)).strip()
    return (note.text([answer]), True) if allowed(answer, note) else (note.text(), False)


__all__ = ["Note", "allowed", "build", "distress", "fields", "money", "rewrite", "shown"]
