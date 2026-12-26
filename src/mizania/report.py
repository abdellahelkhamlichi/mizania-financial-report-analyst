"""The PDF note: two pages at most. Each figure is followed by the page of the annual report it comes from."""

from __future__ import annotations

import io
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from mizania.analysis.note import money, shown
from mizania.analysis.profile import METRICS
from mizania.config import fields
from mizania.service import Desk

INK, SOFT, LINE, RIGHT, WAIT = (colors.HexColor(c) for c in ("#1d2430", "#5c6675", "#d5dae1", "#1c6b4a", "#b4540a"))
WORDS = {
    "title": {"en": "Financial note", "fr": "Note financière"},
    "figures": {"en": "Main figures", "fr": "Principaux chiffres"}, "ratios": {"en": "Ratios", "fr": "Ratios"},
    "review": {"en": "To check by a person before use", "fr": "À vérifier par une personne avant tout usage"},
    "page": {"en": "p.", "fr": "p."}, "none": {"en": "Nothing is waiting for a review.", "fr": "Aucun chiffre n'attend de vérification."},
    "why": {"no witness": {"en": "nothing in the report confirms it", "fr": "rien dans le rapport ne le confirme"}},
    "how": {"en": "Every figure was copied by a program from the page given next to it and confirmed by at least one check: an addition, an accounting "
                  "rule, or another report. Figures marked ? are not confirmed. No language model computed or wrote a number here. "
                  "This note describes a report; it is not advice to buy or sell.",
            "fr": "Chaque chiffre a été recopié par un programme depuis la page indiquée, puis confirmé par au moins un contrôle : une addition, une règle "
                  "comptable ou un autre rapport. Les chiffres marqués ? ne sont pas confirmés. Aucun modèle de langage n'a calculé ni écrit de nombre ici. "
                  "Cette note décrit un rapport ; ce n'est pas un conseil d'achat ou de vente."},
    "risk": {"en": "Probability of failure within a year, by a model trained on listed American companies",
             "fr": "Probabilité de défaillance dans l'année, selon un modèle appris sur des sociétés américaines cotées"},
}
MAIN = ("revenue", "gross_profit", "operating_income", "net_income", "total_assets", "equity_total", "long_term_debt", "cash", "operating_cash_flow",
        "capex", "dividends")
SHORT = ("growth", "operating_margin", "net_margin", "roe", "current_ratio", "interest_cover", "debt_ebitda", "dso", "dpo", "fcf")


def _fonts() -> tuple[str, str]:
    for folder in ("/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu", "/usr/share/fonts/TTF"):
        plain, bold = Path(folder, "DejaVuSans.ttf"), Path(folder, "DejaVuSans-Bold.ttf")
        if plain.exists() and bold.exists():
            pdfmetrics.registerFont(TTFont("Body", str(plain)))
            pdfmetrics.registerFont(TTFont("Strong", str(bold)))
            return "Body", "Strong"
    return "Helvetica", "Helvetica-Bold"


def make(desk: Desk, key: str, language: str = "fr") -> bytes:
    report, plain, bold = desk.get(key), *_fonts()
    analysis = desk.analysis(key, language)
    facts = report.verdicts
    years = sorted({y for n, y in facts if n in ("revenue", "total_assets")})[-3:][::-1]

    def style(name, size=9.0, colour=INK, font=plain, **more):
        return ParagraphStyle(name, fontName=font, fontSize=size, leading=size * 1.45, textColor=colour, **more)

    body, small, head = style("body", 9.6), style("small", 7.6, SOFT), style("head", 11, INK, bold, spaceBefore=9, spaceAfter=3)
    cell, right = style("cell", 8.6), style("right", 8.6, alignment=TA_RIGHT)
    flow = [Paragraph(WORDS["title"][language], style("title", 19, INK, bold)), Paragraph(_safe(report.name), style("sub", 10, SOFT)), Spacer(1, 5),
            HRFlowable(width="100%", thickness=0.8, color=LINE), Spacer(1, 7)]
    if analysis["note"]:
        flow.append(Paragraph(_safe(analysis["note"]["text"]), body))
    flow.append(Paragraph(WORDS["figures"][language], head))

    def figure(v) -> Paragraph:
        if v is None:
            return Paragraph("—", right)
        mark = "" if v.accepted else f' <font color="{WAIT.hexval().replace("0x", "#")}">?</font>'
        return Paragraph(f'{money(v.fact.value, language)}{mark} <font size="6.6" color="#5c6675">{WORDS["page"][language]}\u202f{v.fact.page}</font>', right)

    rows = [[Paragraph(fields()[n].names[language], cell), *(figure(facts.get((n, y))) for y in years)] for n in MAIN if any((n, y) in facts for y in years)]
    flow.append(_table([["", *map(str, years)], *rows], bold, [62 * mm, *[36 * mm] * len(years)]))
    flow.append(Paragraph(WORDS["ratios"][language], head))
    rows = []
    for n in SHORT:
        if n in analysis["ratios"]:
            by = analysis["ratios"][n]["by_year"]
            unit = METRICS[n][2]
            cells = [Paragraph("—" if str(y) not in by else shown(by[str(y)]["value"], unit, language) + ("" if by[str(y)]["status"] == "answered" else " ?"),
                               right) for y in years]
            rows.append([Paragraph(METRICS[n][0][language], cell), *cells])
    flow.append(_table([["", *map(str, years)], *rows], bold, [62 * mm, *[36 * mm] * len(years)]))
    risk = analysis["distress"]
    if risk and risk["probability"] is not None:
        flow += [Spacer(1, 4), Paragraph(f"{WORDS['risk'][language]} : <b>{shown(100 * risk['probability'], 'percent', language)}</b>", cell)]
    flow.append(Paragraph(WORDS["review"][language], head))
    waiting = [v for (_, y), v in sorted(facts.items()) if y == years[0] and not v.accepted] if years else []
    for v in waiting[:12]:
        reason = "; ".join(v.doubts) if v.doubts else WORDS["why"]["no witness"][language]
        flow.append(Paragraph(f"{fields()[v.fact.field].names[language]} {v.fact.year} : {_safe(v.fact.printed)} ({WORDS['page'][language]} {v.fact.page}) – "
                              f'<font color="#5c6675">{_safe(reason)}</font>', cell))
    if not waiting:
        flow.append(Paragraph(WORDS["none"][language], cell))
    flow += [Spacer(1, 8), HRFlowable(width="100%", thickness=0.8, color=LINE), Spacer(1, 4), Paragraph(WORDS["how"][language], small)]
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=17 * mm, bottomMargin=15 * mm, title="MIZANIA",
                      author="MIZANIA").build(flow)
    return out.getvalue()


def _table(rows, bold, widths) -> Table:
    table = Table(rows, colWidths=widths, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), bold, 8.6), ("TEXTCOLOR", (0, 0), (-1, 0), SOFT), ("ALIGN", (1, 0), (-1, 0), "RIGHT"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.7, INK), ("LINEBELOW", (0, 1), (-1, -1), 0.35, LINE), ("TOPPADDING", (0, 0), (-1, -1), 1.6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6), ("LEFTPADDING", (0, 0), (0, -1), 0), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    return table


def _safe(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
