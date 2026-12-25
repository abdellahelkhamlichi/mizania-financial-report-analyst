"""A small report of a company that does not exist, printed as a PDF, in English or in French."""

from __future__ import annotations

import io

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

EN = {
    "balance": ("CONSOLIDATED BALANCE SHEETS", [
        ("ASSETS", None), ("Cash and cash equivalents", (120, 95)), ("Accounts receivable, net", (310, 280)), ("Inventories", (205, 190)),
        ("Total current assets", (635, 565)), ("Property and equipment, net", (840, 800)), ("Goodwill", (150, 150)),
        ("Total assets", (1625, 1515)),
        ("LIABILITIES AND EQUITY", None), ("Accounts payable", (260, 240)), ("Accrued liabilities", (95, 90)),
        ("Total current liabilities", (355, 330)), ("Long-term debt", (420, 450)), ("Total liabilities", (775, 780)), ("Common stock", (300, 300)),
        ("Retained earnings", (550, 435)), ("Total stockholders' equity", (850, 735)), ("Total liabilities and stockholders' equity", (1625, 1515))]),
    "income": ("CONSOLIDATED STATEMENTS OF INCOME", [
        ("Net sales", (2400, 2200)), ("Cost of sales", (1500, 1400)), ("Gross profit", (900, 800)),
        ("Selling, general and administrative expenses", (600, 560)),
        ("Operating income", (300, 240)), ("Interest expense", (30, 33)), ("Income before income taxes", (270, 207)),
        ("Provision for income taxes", (70, 52)), ("Net income", (200, 155)), ("Earnings per share - basic", (2.0, 1.55)),
        ("Weighted average shares", (100, 100)), ("Dividends per share", (0.85, 0.8))]),
    "cash_flow": ("CONSOLIDATED STATEMENTS OF CASH FLOWS", [
        ("OPERATING ACTIVITIES", None), ("Net income", (200, 155)), ("Depreciation and amortization", (90, 85)),
        ("Accounts receivable", (-30, -12)), ("Inventories", (-15, 4)), ("Accounts payable", (25, 10)),
        ("Net cash provided by operating activities", (270, 242)), ("INVESTING ACTIVITIES", None), ("Capital expenditures", (-130, -120)),
        ("Net cash used in investing activities", (-130, -120)), ("FINANCING ACTIVITIES", None), ("Repayment of debt", (-30, -40)),
        ("Dividends paid", (-85, -80)), ("Net cash used in financing activities", (-115, -120)),
        ("Net increase in cash and cash equivalents", (25, 2)), ("Cash and cash equivalents at beginning of year", (95, 93)),
        ("Cash and cash equivalents at end of year", (120, 95))]),
}
FR = {
    "balance": ("ÉTAT DE LA SITUATION FINANCIÈRE CONSOLIDÉE", [
        ("Goodwill", (1250.5, 1250.5)), ("Immobilisations corporelles", (3912.6, 4111.7)), ("Actif non courant", (5163.1, 5362.2)),
        ("Stocks et en-cours", (2974.2, 2694.1)), ("Créances clients", (1203.6, 894.9)), ("Trésorerie et équivalents de trésorerie", (383.2, 770.1)),
        ("Actif courant", (4561.0, 4359.1)), ("TOTAL ACTIF", (9724.1, 9721.3)), ("Capital", (944.9, 944.9)), ("Réserves", (3907.2, 4082.1)),
        ("Capitaux propres part du groupe", (4852.1, 5027.0)), ("Dettes financières non courantes", (579.0, 640.3)),
        ("Passif non courant", (579.0, 640.3)), ("Dettes fournisseurs", (3293.0, 3054.0)), ("Autres créditeurs", (1000.0, 1000.0)),
        ("Passif courant", (4293.0, 4054.0)), ("TOTAL PASSIF ET CAPITAUX PROPRES", (9724.1, 9721.3))]),
}


def report(statements: dict = EN, years=(2023, 2022), unit: str = "(In millions, except per share data)", french: bool = False,
           change=None) -> bytes:
    """`change(statement, label, values)` returns other values: used to plant mistakes."""
    out = io.BytesIO()
    pdf = canvas.Canvas(out, pagesize=A4, invariant=1)
    pdf.setFont("Helvetica", 11)
    pdf.drawString(72, 700, "Annual report of a company that does not exist")
    pdf.showPage()
    for name, (title, rows) in statements.items():
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(72, 790, title)
        pdf.setFont("Helvetica", 9)
        pdf.drawString(72, 776, unit)
        for x, year in zip((430, 520), years, strict=True):
            pdf.drawRightString(x, 758, str(year))
        y = 740
        for label, values in rows:
            pdf.drawString(72, y, label)
            if values and change:
                values = change(name, label, values)
            for x, v in zip((430, 520), values or (), strict=False):
                pdf.drawRightString(x, y, _show(v, french))
            y -= 15
        pdf.showPage()
    pdf.save()
    return out.getvalue()


def _show(v: float, french: bool) -> str:
    text = f"{abs(v):,.1f}" if french else f"{abs(v):,.2f}" if v != int(v) else f"{abs(int(v)):,}"
    if french:
        text = text.replace(",", "\u00a0").replace(".", ",")
    return f"({text})" if v < 0 else text
