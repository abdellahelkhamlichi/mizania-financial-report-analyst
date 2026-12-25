import pytest
from samples import EN, FR, report

from mizania.analyse import read
from mizania.documents.numbers import parse, scale
from mizania.documents.pages import Document


@pytest.mark.parametrize("text,french,value", [
    ("1,577", False, 1577), ("(1,577)", False, -1577), ("$ 12.5", False, 12.5), ("—", False, 0), ("12%", False, None), ("Note 4", False, None),
    ("12 589,2", True, 12589.2), ("1.234,5", True, 1234.5), ("-4 940", True, -4940), ("(6 993)", True, -6993), ("9 389", True, 9389)])
def test_printed_figures(text, french, value):
    assert parse(text, french) == value


def test_units():
    assert scale("(In millions, except per share data)") == 1e6
    assert scale("(in thousands)") == 1e3
    assert scale("En millions de dirhams") == 1e6
    assert scale("Consolidated balance sheets") is None


def test_a_whole_report_is_read_and_every_figure_keeps_its_place():
    reading = read(Document(report()), 2023)
    assert {s: f.pages for s, f in reading.found.items()} == {"balance": (2,), "income": (3,), "cash_flow": (4,)}
    facts = {(f.field, f.year): f for f in reading.facts}
    assert facts["revenue", 2023].value == 2400e6 and facts["revenue", 2022].value == 2200e6
    assert facts["capex", 2023].value == 130e6
    assert facts["total_assets", 2023].page == 2
    x0, y0, x1, y1 = facts["total_assets", 2023].box
    assert 390 < x0 < x1 <= 431 and 0 < y0 < y1 < 842


def test_french_report():
    reading = read(Document(report(FR, unit="(En millions de dirhams)", french=True)), 2023, french=True)
    facts = {(f.field, f.year): f.value for f in reading.facts}
    assert facts["total_assets", 2023] == pytest.approx(9724.1e6)
    assert facts["inventories", 2022] == pytest.approx(2694.1e6)
    assert facts["long_term_debt", 2023] == pytest.approx(579e6)
    assert reading.judged()["total_assets", 2023].accepted


def test_a_file_without_statements_gives_nothing():
    reading = read(Document(report({"income": ("OUR HISTORY", EN["income"][1][:2])})), 2023)
    assert reading.facts == [] and len(reading.notes) == 4


def test_a_year_that_ends_in_early_january_belongs_to_the_year_before():
    from mizania.documents.pages import Page, Word
    from mizania.documents.table import find_years

    def line(y, *items):
        return tuple(Word(t, x, y, x + 6 * len(t), y + 9) for t, x in items)

    rows = [line(100 + 12 * k, ("Line", 40), (f"{k + 1},500", 390), (f"{k + 2},700", 490)) for k in range(6)]
    page = Page(1, 595, 842, (line(60, ("January", 370), ("3,", 415), ("December", 470), ("28,", 522)), line(72, ("2016", 395), ("2014", 495)), *rows))
    assert [y for y, _ in find_years(page, 2015)] == [2015, 2014]


def test_the_tax_is_stored_as_a_cost_whatever_its_parentheses_mean():
    costs = ("Cost of sales", "Interest expense", "Provision for income taxes")
    signed = {**EN, "income": (EN["income"][0], [(x, tuple(-n for n in v) if x in costs else v) for x, v in EN["income"][1]])}
    facts = {(f.field, f.year): f.value for f in read(Document(report(signed)), 2023).facts}
    assert facts["income_tax", 2023] == 70e6 and facts["cost_of_revenue", 2023] == 1500e6
    gain = {**EN, "income": (EN["income"][0], [(x, {"Income before income taxes": (-270, 207), "Provision for income taxes": (-70, 52),
                                                    "Net income": (-200, 155)}.get(x, v)) for x, v in EN["income"][1]])}
    assert {(f.field, f.year): f.value for f in read(Document(report(gain)), 2023).facts}["income_tax", 2023] == -70e6


def test_the_net_amount_is_read_not_the_gross_one():
    rows = [("Accounts receivable", (330, 300)), ("Less Allowance for credit losses", (20, 20)), *EN["balance"][1][2:]]
    statements = {**EN, "balance": (EN["balance"][0], [EN["balance"][1][1], *rows])}
    facts = {(f.field, f.year): f.value for f in read(Document(report(statements)), 2023).facts}
    assert facts["receivables", 2023] == 310e6
