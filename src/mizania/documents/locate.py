"""Find the pages that hold the three main statements, among hundreds. No model is needed for this."""

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import product

from mizania.documents.pages import Document, squash

STATEMENTS = ("balance", "income", "cash_flow")

TITLES = {
    "balance": r"balancesheets?|statements?offinancialposition|statements?offinancialcondition|bilan(?!s?dessocietes)|"
               r"etat(?:consolide)?delasituationfinanciere|situationfinancieresconsolidee",
    "income": r"statements?of(?:consolidated)?(?:comprehensive)?(?:loss)?(?:operations|income|earnings|netincome)|incomestatements?|"
              r"statements?ofconsolidated(?:operations|income|earnings)|compte(?:s)?deresultat|comptedeproduitsetcharges|resultatconsolide",
    "cash_flow": r"statements?of(?:consolidated)?cashflows?|cashflows?statements?|cashflowsstatements?|"
                 r"tableaudes?flux|fluxdetresorerie|tableaudefinancement",
}
CONTENT = {
    "balance": ("totalassets|totaldelactif|totalactif|totalgeneral", "totalcurrentliabilities|totalpassifscourants|passifcourant|passifcirculant",
                "retainedearnings|accumulateddeficit|reinvestedearnings|accumulatedearnings|reserves|earningsreinvested",
                "goodwill|property|inventor|immobilisations|stocks", "liabilitiesand|totalpassif|totaldupassif|passif"),
    "income": ("netincome|netearnings|netloss|earningsincluding|resultatnet", "pershare|parshare|paraction",
               "incometax|impot", "revenue|netsales|sales|chiffredaffaires|produits",
               "interest|resultatfinancier|resultatoperationnel|resultatdexploitation"),
    "cash_flow": ("operatingactivities|cash(?:flows?)?(?:from|providedby|generatedby)operations|"
                  r"activiteoperationnelle|activitesoperationnelles|exploitation",
                  "investingactivities|cash.{0,20}(?:from|in|for)investing|investissement",
                  "financingactivities|cash.{0,20}(?:from|in|for)financing|financement",
                  "depreciation|amortissement|amortization", "endof(?:year|period|fiscal|the)|cloture|atend|finde"),
}
OPENING = {"balance": r"totalassets|totalactif|totaldelactif", "income": CONTENT["income"][3], "cash_flow": CONTENT["cash_flow"][0]}
AVOID = r"parentcompanyonly|condensedfinancialinformation|scheduleiconden|proforma|selectedfinancialdata|percentageof|quarterly|unaudited"
FIGURE = re.compile(r"\d{1,3}(?:[,.\u00a0\u202f ]\d{3})+|\(\d+\)|\b\d{2,}\b")


@dataclass(frozen=True)
class Found:
    statement: str
    pages: tuple[int, ...]
    score: float


def score(statement: str, text: str) -> float:
    """How much a page looks like the statement itself, not like a comment on it."""
    top = squash("".join(text.splitlines(keepends=True)[:14]))
    whole = squash(text)
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) < 12:
        return 0.0
    hits = sum(bool(re.search(pattern, whole)) for pattern in CONTENT[statement])
    if hits < 3:
        return 0.0
    figures = sum(1 for line in lines if FIGURE.search(line)) / len(lines)
    long_lines = sum(len(line) > 130 for line in lines) / len(lines)
    if statement == "income":
        figures -= 2 * (not re.search(CONTENT["income"][3], whole))  # no sales: the statement of comprehensive income, printed next to it
    title = bool(re.search(TITLES[statement], top)) or any(
        len(line) < 70 and re.fullmatch(rf"(?:consolidated|etat)?(?:{TITLES[statement]})(?:consolidee?s?)?", squash(line)) for line in lines)
    return 3 * title + hits + 3 * figures - 6 * long_lines - 3 * bool(re.search(AVOID, top)) - (0.5 if "pro forma" in text.lower() else 0)


def promising(raw: str) -> bool:
    """Cheap test on unordered text, to avoid reading the position of every letter of every page."""
    whole = squash(raw)
    return any(sum(bool(re.search(p, whole)) for p in CONTENT[s]) >= (2 if re.search(TITLES[s], whole) else 3) for s in STATEMENTS)


def locate(texts: dict[int, str]) -> dict[str, Found]:
    """Pages of each statement. `texts`: page number -> text in reading order, for promising pages and their neighbours.

    The three statements stand close together in a report, a few pages apart. Among good candidates, the closest trio wins; this sets
    aside summaries printed earlier and statements of other companies printed later.
    """
    candidates = {}
    for statement in STATEMENTS:
        ranked = sorted(((_score_with_next(statement, n, texts), n) for n in texts), key=lambda x: (-round(x[0], 2), x[1]))
        good = [x for x in ranked if x[0] >= 6][:5]
        candidates[statement] = good or [(0.0, None)]
    trios = sorted(product(*candidates.values()), key=_trio, reverse=True)
    limit = _trio(trios[0])[0] - 1.5                                 # a report can also hold the statements of a joint venture, further on
    close = [t for t in trios if _trio(t)[0] >= limit and _spread(t) <= _spread(trios[0]) + 1
             and all(p for _, p in t) == all(p for _, p in trios[0])]
    best = min(close, key=lambda t: (min((p for _, p in t if p), default=0), -_trio(t)[0]))
    found = {}
    for statement, (value, page) in zip(STATEMENTS, best, strict=True):
        if page is None:
            continue
        pages = [page]
        after = page + 2 if len(texts.get(page + 1, "").split()) < 5 else page + 1           # a page with nothing but its number
        if after in texts and _runs_over(statement, texts[page], texts[after]):
            pages.append(after)
        elif page - 1 in texts and not re.search(OPENING[statement], squash(texts[page])) and _runs_over(
                statement, texts[page - 1], texts[page]):
            pages.insert(0, page - 1)
        found[statement] = Found(statement, tuple(pages), round(value, 2))
    return found


def _score_with_next(statement: str, page: int, texts: dict[int, str]) -> float:
    """Assets on one page, liabilities on the next, with the same title: together they make one balance sheet."""
    alone = score(statement, texts[page])
    after = texts.get(page + 1, "")
    if alone or statement != "balance" or not re.search(r"totalassets|totalactif", squash(texts[page])):
        return alone
    heads = [re.search(TITLES[statement], squash("".join(t.splitlines(keepends=True)[:14]))) for t in (texts[page], after)]
    return score(statement, texts[page] + "\n" + after) if all(heads) else 0.0


def _spread(trio) -> int:
    pages = [p for _, p in trio if p is not None]
    return max(pages) - min(pages) if pages else 0


def _trio(trio) -> tuple[float, int]:
    return sum(v for v, _ in trio) - 0.12 * _spread(trio), -min((p for _, p in trio if p is not None), default=0)


def statements(document: Document) -> dict[str, Found]:
    """Locate the statements of a file."""
    wanted: set[int] = set()
    for n in range(1, len(document) + 1):
        if promising(document.raw_text(n)):
            wanted |= {n - 1, n, n + 1, n + 2}
    return locate({n: document.page(n).text for n in sorted(wanted) if 1 <= n <= len(document)})


CLOSING = {
    "balance": r"^total(?:liabilities|capitali[sz]ation).{0,60}(?:equity|deficit|investment|liabilities)|^total(?:du)?passif|^totalcapitauxpropreset",
    "income": r"pershare|paraction|netincome|netearnings|resultatnet",
    "cash_flow": r"^(?:total)?(?:cash|balance).{0,90}(?:endof|attheend|december31|end$|ending$)|^endingcash|^tresorerie.{0,60}(?:cloture|finde)",
}


def _runs_over(statement: str, first: str, second: str) -> bool:
    """The closing line of a statement is missing on the first page and present on the next."""
    dense = statement == "cash_flow" or sum(1 for line in second.splitlines() if FIGURE.search(line)) >= 2
    return (bool(re.search(OPENING[statement], squash(first))) and dense
            and not _closes(statement, first) and _closes(statement, second))


def _closes(statement: str, text: str) -> bool:
    if statement == "income":
        return bool(re.search(CLOSING[statement], squash(text)))
    return any(FIGURE.search(line) and re.search(CLOSING[statement], re.sub(r"\d+$", "", squash(line))) for line in text.splitlines())
